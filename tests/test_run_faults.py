"""Fault injection for the orchestrator: resume and retry under the failures a real run meets. No network, no
spend: every stage is a stub, every provider a fake transport.

1. a process killed mid-stage (SIGKILL between two artifact writes, and between a temp write and its rename)
2. a corrupted cache entry and a corrupted stage artifact (detected, discarded, recomputed; never a crash)
3. a rate-limited / overloaded provider (429/529 with retry-after, then success; then permanent -> BLOCKED)
4. credit exhausted mid-run (BUDGET_EXHAUSTED, resumable later without redoing finished stages)
5. disk full on an artifact write (clean BLOCKED, the previous artifact intact, no temp debris)
6. two orchestrators on one run dir (one wins; the other exits at once with a clear message)
"""

from __future__ import annotations

import errno
import io
import json
import os
import signal
import subprocess
import sys
import time
import urllib.error
from pathlib import Path

import pytest
from pydantic import BaseModel

from studio import cache as C
from studio import llm
from studio.run.checkpoint import Checkpoint
from studio.run.contracts import Artifact, StageOutput
from studio.run.orchestrator import DAG, Orchestrator
from studio.run.stage import Stage
from studio.run.store import RunStore

ROOT = Path(__file__).resolve().parents[1]


# ---------------------------------------------------------------- stub stages (importable by a child process)

def _log_call(ctx, what: str) -> None:
    """Calls are counted in a file, so a killed child process's calls count too."""
    with (ctx.run_dir / "calls.log").open("a") as f:
        f.write(what + "\n")


def calls(run_dir: Path) -> list[str]:
    f = run_dir / "calls.log"
    return f.read_text().split() if f.exists() else []


class TextOut(StageOutput):
    file: Artifact
    text: str = ""


class Step(BaseModel):
    value: str


class A(Stage):
    name = "a"
    output = TextOut

    def run(self, ctx):
        _log_call(ctx, "a")
        f = ctx.work / "a.txt"
        f.write_text(ctx.overrides.get("say", "alpha"))
        return TextOut(file=ctx.artifact(f), text=f.read_text())


class B(Stage):
    """Two checkpointed steps, each a paid call. FAULT_KILL=b.between kills the process after step 1 is saved."""
    name = "b"
    needs = {"a": TextOut}
    output = TextOut

    def run(self, ctx):
        _log_call(ctx, "b")
        cp = Checkpoint(ctx.work, "b")

        def step(n):
            def fn():
                _log_call(ctx, f"b.step{n}")
                return Step(value=f"{ctx.inputs['a'].text}-{n}")
            return fn
        s1 = cp.step("one", Step, step(1))
        if os.environ.get("FAULT_KILL") == "b.between":
            os.kill(os.getpid(), signal.SIGKILL)
        s2 = cp.step("two", Step, step(2))
        f = ctx.work / "b.txt"
        f.write_text(f"{s1.value}+{s2.value}")
        return TextOut(file=ctx.artifact(f), text=f.read_text())


class Cc(Stage):
    name = "c"
    needs = {"b": TextOut}
    output = TextOut

    def run(self, ctx):
        _log_call(ctx, "c")
        if ctx.overrides.get("provider"):
            _call_provider(ctx.overrides["provider"])
        if ctx.overrides.get("spend"):
            ctx.ledger.log(agent="c.call", usd=float(ctx.overrides["spend"]))
        f = ctx.work / "c.txt"
        f.write_text(ctx.inputs["b"].text + "!" + ctx.overrides.get("suffix", ""))
        if os.environ.get("FAULT_WAIT_FOR"):  # hold the run open until the test says go
            deadline = time.time() + 30
            while not Path(os.environ["FAULT_WAIT_FOR"]).exists() and time.time() < deadline:
                time.sleep(0.05)
        return TextOut(file=ctx.artifact(f), text=f.read_text())


class D(Stage):
    name = "d"
    needs = {"c": TextOut}
    output = TextOut

    def run(self, ctx):
        _log_call(ctx, "d")
        f = ctx.work / "d.txt"
        f.write_text(ctx.inputs["c"].text.lower())
        return TextOut(file=ctx.artifact(f), text=f.read_text())


def dag():
    return DAG([A(), B(), Cc(), D()])


def _call_provider(kind: str) -> None:
    """A model call from inside a stage, through the real OpenRouter client and a fake transport (FAKE_PROVIDER)."""
    c = llm.OpenRouterLLM(transport=FAKE_PROVIDER[kind])
    c.structured(system="s", prompt="p", schema=Ok, agent="stage.call", model="anthropic/claude-x")


class Ok(BaseModel):
    ok: bool


def _http_error(code: int, retry_after: str | None = None) -> urllib.error.HTTPError:
    hdrs = {"Retry-After": retry_after} if retry_after else {}
    return urllib.error.HTTPError("https://openrouter.ai/api/v1/chat/completions", code, "err", hdrs,
                                  io.BytesIO(b'{"error": {"message": "slow down"}}'))


def _answer(body):
    return {"model": body["model"], "choices": [{"finish_reason": "stop", "message": {"content": '{"ok": true}'}}],
            "usage": {"cost": 0.0}}


def _always(code):
    def t(body):
        raise _http_error(code, "2")
    return t


FAKE_PROVIDER = {"rate_limited": _always(429), "overloaded": _always(529), "no_credit": _always(402),
                 "ok": _answer}


def quiet():
    return {"say": lambda *_: None}


def orch(st, ov=None):
    return Orchestrator(dag(), st, ov if ov is not None else st.meta().get("overrides", {}), **quiet())


def _child(tmp_path: Path, env: dict, run_id: str = "a_topic", extra: str = "") -> subprocess.CompletedProcess:
    code = ("import sys; sys.path.insert(0, %r);" % str(ROOT) + extra +
            "from tests.test_run_faults import dag; from studio.run.store import RunStore;"
            "from studio.run.orchestrator import Orchestrator;"
            "st = RunStore.create('a topic', root=%r, run_id=%r);"
            "r = Orchestrator(dag(), st, {}, say=print).run(); print('STATUS', r.status, r.reasons)"
            % (str(tmp_path), run_id))
    return subprocess.run([sys.executable, "-c", code], env={**os.environ, **env}, capture_output=True, text=True,
                          timeout=120, check=False)


def _debris(run_dir: Path) -> list[Path]:
    return [p for p in run_dir.rglob("*") if p.name.startswith(".") and ".tmp" in p.name]


@pytest.fixture(autouse=True)
def _env(monkeypatch):
    for k in ("FAULT_KILL", "FAULT_WAIT_FOR", "STUDIO_LLM_BUDGET_USD"):
        monkeypatch.delenv(k, raising=False)


@pytest.fixture
def slept(monkeypatch):
    """The retry pauses a provider client asked for (none of them slept for real)."""
    got: list[float] = []
    monkeypatch.setattr(time, "sleep", got.append)
    return got


# ---------------------------------------------------------------- 1. killed mid-stage

def test_sigkill_between_two_artifact_writes_resumes_without_redoing_anything_finished(tmp_path):
    p = _child(tmp_path, {"FAULT_KILL": "b.between"})
    assert p.returncode == -signal.SIGKILL, p.stderr
    st = RunStore.open(tmp_path / "a_topic")
    assert calls(st.dir) == ["a", "b", "b.step1"]
    assert st.record("a") and st.record("b") is None  # no output for the stage that died: it is not "done"
    assert (st.work_dir("b") / "state" / "b" / "one.json").exists()  # its first step's checkpoint survived
    res = orch(st, {}).run()
    assert res.status == "LOCKED"
    # a is not rerun; b reruns but does not repay step 1; c and d run once
    assert calls(st.dir) == ["a", "b", "b.step1", "b", "b.step2", "c", "d"]
    assert (st.work_dir("b") / "b.txt").read_text() == "alpha-1+alpha-2"
    assert _debris(st.dir) == []


def test_sigkill_between_the_temp_write_and_the_rename_leaves_no_half_output(tmp_path):
    """The kill lands inside RunStore.save: the temp file is written and fsynced, the rename never happens."""
    hook = ("import os, signal, pathlib;"
            "_r = pathlib.Path.replace;"
            "pathlib.Path.replace = lambda self, t: os.kill(os.getpid(), signal.SIGKILL) "
            "if str(t).endswith('stages/c/output.json') else _r(self, t);")
    p = _child(tmp_path, {}, extra=hook)
    assert p.returncode == -signal.SIGKILL, p.stderr
    st = RunStore.open(tmp_path / "a_topic")
    assert st.record("c") is None and list(st.stage_dir("c").glob(".output.json.*.tmp"))  # torn: only a temp file
    res = orch(st, {}).run()
    assert res.status == "LOCKED" and calls(st.dir) == ["a", "b", "b.step1", "b.step2", "c", "c", "d"]
    assert _debris(st.dir) == []  # the resume swept the dead process's temp file


# ---------------------------------------------------------------- 2. corruption

@pytest.mark.parametrize("garbage", [b"", b"{\"key\": \"abc\", \"outp", b"[1, 2, 3]", b"\x00\xff\xfe", b"null",
                                     b'{"key": 5, "output": "not an object"}'])
def test_a_corrupted_stage_output_is_discarded_and_recomputed(tmp_path, garbage):
    st = RunStore.create("t", root=tmp_path)
    assert orch(st, {}).run().status == "LOCKED"
    (st.stage_dir("c") / "output.json").write_bytes(garbage)
    res = orch(st, {}).run()
    assert res.status == "LOCKED", res.reasons
    assert calls(st.dir) == ["a", "b", "b.step1", "b.step2", "c", "d", "c"]  # only c reruns (same text: d cached)
    assert json.loads((st.stage_dir("c") / "output.json").read_text())["output"]["text"] == "alpha-1+alpha-2!"


def test_a_truncated_artifact_file_reruns_its_stage(tmp_path):
    st = RunStore.create("t", root=tmp_path)
    orch(st, {}).run()
    f = st.work_dir("b") / "b.txt"
    f.write_bytes(f.read_bytes()[:3])
    assert orch(st, {}).run().status == "LOCKED"
    assert calls(st.dir)[6:] == ["b"]  # b reruns from its checkpoints (no step repaid); c, d cached


def test_corrupted_run_bookkeeping_never_crashes_the_run(tmp_path):
    """sendbacks.json, status.json, a torn events.jsonl line, a corrupt output under --from, a stale checkpoint."""
    st = RunStore.create("t", root=tmp_path)
    orch(st, {}).run()
    (st.dir / "sendbacks.json").write_text("{\"iterations\": ")
    (st.dir / "status.json").write_text("garbage")
    with (st.dir / "events.jsonl").open("a") as f:
        f.write('{"t": "2026-01-01", "event": "sta')
    (st.stage_dir("d") / "output.json").write_text("{not json")
    (st.work_dir("b") / "state" / "b" / "two.json").write_text("{\"val")
    assert st.status() is None and st.sendbacks()["iterations"] == 0
    assert st.events()[-1]["event"] in ("finish", "skip", "done")
    res = orch(st, {}).run(from_stage="c")
    assert res.status == "LOCKED", res.reasons
    assert calls(st.dir)[6:] == ["c", "d"]


def test_a_corrupted_cache_entry_is_discarded_and_remade(tmp_path):
    c = C.ContentCache(tmp_path / "k", kind="json")
    k = c.key("question")
    assert c.get_or_make_json(k, lambda: {"answer": 42}) == {"answer": 42}
    c.path(k, ".json").write_bytes(b"{\"answ")  # a torn or bit-rotted entry
    made = []
    assert c.get_or_make_json(k, lambda: made.append(1) or {"answer": 42}) == {"answer": 42}
    assert made == [1] and json.loads(c.path(k, ".json").read_text()) == {"answer": 42}
    assert c.stats()["corrupt"] == 1
    # bytes entries with a validator
    kb = c.key("blob")
    c.put_bytes(kb, b"short", ".bin")
    data = c.get_or_make_bytes(kb, lambda: b"the full blob", ".bin", valid=lambda b: len(b) > 8)
    assert data == b"the full blob" and c.path(kb, ".bin").read_bytes() == b"the full blob"


def test_a_corrupted_llm_cache_entry_is_remade_not_returned(tmp_path, monkeypatch):
    monkeypatch.setenv("STUDIO_CACHE", "1")
    C.reset_registry()
    sent = []

    def transport(body):
        sent.append(body)
        return _answer(body)
    agent = next(iter(llm.CACHE_AGENTS))
    c = llm.CachedLLM(llm.OpenRouterLLM(transport=transport), tmp_path / "llm")
    kw = dict(system="s", prompt="p", schema=Ok, agent=agent, model="anthropic/claude-x")
    assert c.structured(**kw).ok and len(sent) == 1
    entry = next(p for p in c.store.entries())
    entry.write_bytes(b"\x00garbage")
    assert c.structured(**kw).ok and len(sent) == 2  # re-asked, not crashed
    assert json.loads(entry.read_text()) == {"ok": True}  # and the entry is good again
    assert c.structured(**kw).ok and len(sent) == 2
    C.reset_registry()


def test_a_corrupted_segment_is_re_rendered(tmp_path):
    from tests.test_run_segments import _fake_runner, beat, plan

    from studio.run import segments as S
    p = plan([beat(i, i * 20, 20) for i in range(3)])
    pj = tmp_path / "plan.json"
    pj.write_text(json.dumps(p))
    store = C.ContentCache(tmp_path / "seg", kind="segment")
    _fake_runner.rendered = []
    S.render_segmented(pj, tmp_path, tmp_path / "out.mp4", store=store, runner=_fake_runner, say=lambda *_: None)
    seg = sorted(store.entries())[0]
    seg.write_bytes(seg.read_bytes()[:200])  # truncated on disk
    _fake_runner.rendered = []
    rep = S.render_segmented(pj, tmp_path, tmp_path / "out.mp4", store=store, runner=_fake_runner, say=lambda *_: None)
    assert len(_fake_runner.rendered) == 1 and len(rep.reused) == 2
    assert S.count_frames(tmp_path / "out.mp4") == 60


# ---------------------------------------------------------------- 3. rate limits and overload

def test_openrouter_honours_retry_after_on_429_and_529_then_answers(slept):
    seq = [_http_error(429, "7"), _http_error(529, "2.5")]

    def transport(body):
        if seq:
            raise seq.pop(0)
        return _answer(body)
    c = llm.OpenRouterLLM(transport=transport)
    c.RETRY_PAUSES = (3.0, 12.0)
    assert c.structured(system="s", prompt="p", schema=Ok, agent="x", model="anthropic/claude-x").ok
    assert slept == [7.0, 2.5]  # the server's retry-after, not our own pause


def test_claude_overload_retries_then_gives_a_typed_error(slept):
    import anthropic
    import httpx2
    from tests.test_run_llm_policy import _claude, _msg

    def err(code, ra=None):
        req = httpx2.Request("POST", "https://api.anthropic.com/v1/messages")
        cls = anthropic.RateLimitError if code == 429 else anthropic.InternalServerError
        return cls("e", response=httpx2.Response(code, request=req, headers={"retry-after": ra} if ra else {}),
                   body=None)
    sent = []
    c = _claude([err(529, "4"), err(429), _msg()], sent)
    assert c.structured(system="s", prompt="p", schema=Ok, agent="x").ok and slept == [4.0, 0.0]
    c = _claude([err(529)] * 3, sent)
    with pytest.raises(llm.ProviderUnavailable) as e:
        c.structured(system="s", prompt="p", schema=Ok, agent="x")
    assert e.value.status == 529 and "3 attempts" in str(e.value)


@pytest.mark.parametrize("kind,code", [("rate_limited", 429), ("overloaded", 529)])
def test_a_provider_that_stays_down_blocks_cleanly_and_the_run_resumes(tmp_path, kind, code, slept):
    st = RunStore.create("t", root=tmp_path)
    res = orch(st, {"stages": {"c": {"provider": kind}}}).run()
    assert res.status == "BLOCKED" and res.exit_code == 2
    assert f"provider unavailable (HTTP {code}" in res.reasons[0] and "crashed" not in res.reasons[0]
    assert "rerun later" in res.reasons[0]
    assert json.loads((st.dir / "status.json").read_text())["status"] == "BLOCKED"
    assert st.record("b") and st.record("c") is None and slept == [2.0, 2.0]  # the server's retry-after, twice
    res = orch(st, {"stages": {"c": {"provider": "ok"}}}).run()
    assert res.status == "LOCKED" and calls(st.dir) == ["a", "b", "b.step1", "b.step2", "c", "c", "d"]


# ---------------------------------------------------------------- 4. credit exhausted

def test_credit_exhausted_at_the_provider_is_budget_exhausted_and_resumable(tmp_path, slept):
    st = RunStore.create("t", root=tmp_path)
    res = orch(st, {"stages": {"c": {"provider": "no_credit"}}}).run()
    assert res.status == "BUDGET_EXHAUSTED" and res.exit_code == 4 and "credit" in res.reasons[0]
    res = orch(st, {"stages": {"c": {"provider": "ok"}}}).run()  # topped up
    assert res.status == "LOCKED" and calls(st.dir).count("a") == 1 and calls(st.dir).count("b.step1") == 1


def test_the_run_budget_spent_mid_stage_stops_and_resumes_with_a_bigger_budget(tmp_path):
    class Gate(Stage):
        """Like the fact gate: reports BUDGET_EXHAUSTED as its output's status when its own budget runs out."""
        name = "gate"
        needs = {"c": TextOut}
        output = StageOutput

        def run(self, ctx):
            _log_call(ctx, "gate")
            if ctx.ledger.remaining("gate") < 1:
                return StageOutput(status="BUDGET_EXHAUSTED", reasons=["gate: no budget for the checks"])
            return StageOutput()
    d = DAG([A(), B(), Cc(), Gate()])
    st = RunStore.create("t", root=tmp_path)
    ov = {"budget": {"total": 1.0}, "stages": {"c": {"spend": 0.5}}}
    res = Orchestrator(d, st, ov, **quiet()).run()
    assert res.status == "BUDGET_EXHAUSTED" and res.stage == "gate"
    res = Orchestrator(d, st, {**ov, "budget": {"total": 5.0}}, **quiet()).run()
    assert res.status == "LOCKED", res.reasons  # the exhausted output was not kept as "done"
    assert calls(st.dir) == ["a", "b", "b.step1", "b.step2", "c", "gate", "gate"]


def test_the_llm_process_cap_mid_stage_is_budget_exhausted(tmp_path, monkeypatch):
    monkeypatch.setenv("STUDIO_LLM_BUDGET_USD", "0")
    st = RunStore.create("t", root=tmp_path)
    res = orch(st, {"stages": {"c": {"provider": "ok"}}}).run()
    assert res.status == "BUDGET_EXHAUSTED" and "model budget spent" in res.reasons[0]
    monkeypatch.delenv("STUDIO_LLM_BUDGET_USD")
    assert orch(st, {"stages": {"c": {"provider": "ok"}}}).run().status == "LOCKED"
    assert calls(st.dir).count("b") == 1


# ---------------------------------------------------------------- 5. disk full

def _enospc_on(monkeypatch, suffix: str | None):
    """Writes through cache.atomic_write_bytes fail with ENOSPC after the temp file is partly written (all writes,
    or only those to a path ending in `suffix`)."""
    real = os.fsync

    def fsync(fd):
        try:
            target = os.readlink(f"/proc/self/fd/{fd}")
        except OSError:
            target = ""
        if ".tmp" in target and (suffix is None or f"{suffix}." in target):
            raise OSError(errno.ENOSPC, "No space left on device")
        return real(fd)
    monkeypatch.setattr(C.os, "fsync", fsync)


def test_disk_full_on_the_output_write_fails_cleanly_and_keeps_the_previous_output(tmp_path, monkeypatch):
    st = RunStore.create("t", root=tmp_path)
    orch(st, {}).run()
    before = (st.stage_dir("c") / "output.json").read_bytes()
    _enospc_on(monkeypatch, "output.json")
    res = orch(st, {"stages": {"c": {"suffix": "?"}}}).run()  # c must rerun; saving its output hits a full disk
    assert res.status == "BLOCKED" and "disk full" in res.reasons[0] and "c" in res.reasons[0]
    assert (st.stage_dir("c") / "output.json").read_bytes() == before  # the previous artifact is intact
    assert _debris(st.dir) == []
    monkeypatch.undo()
    assert orch(st, {"stages": {"c": {"suffix": "?"}}}).run().status == "LOCKED"


def test_disk_full_everywhere_still_returns_a_status_and_releases_the_lock(tmp_path, monkeypatch):
    st = RunStore.create("t", root=tmp_path)
    orch(st, {}).run()
    _enospc_on(monkeypatch, None)
    res = orch(st, {"stages": {"c": {"suffix": "?"}}}).run()
    assert res.status == "BLOCKED" and "disk full" in res.reasons[0]
    assert _debris(st.dir) == []
    with st.lock():  # released
        pass


# ---------------------------------------------------------------- 6. two orchestrators on one run

def test_a_second_orchestrator_on_the_same_run_exits_clearly(tmp_path):
    go = tmp_path / "go"
    first = subprocess.Popen([sys.executable, "-c", (
        "import sys; sys.path.insert(0, %r);"
        "from tests.test_run_faults import dag; from studio.run.store import RunStore;"
        "from studio.run.orchestrator import Orchestrator;"
        "st = RunStore.create('a topic', root=%r);"
        "r = Orchestrator(dag(), st, {}, say=lambda *_: None).run(); print('STATUS', r.status)")
        % (str(ROOT), str(tmp_path))], env={**os.environ, "FAULT_WAIT_FOR": str(go)}, stdout=subprocess.PIPE, text=True)
    try:
        run_dir = tmp_path / "a_topic"
        deadline = time.time() + 30
        while "c" not in calls(run_dir) and time.time() < deadline:  # the first one holds the lock inside c
            time.sleep(0.05)
        meta = (run_dir / "run.json").read_text()
        t0 = time.time()
        second = subprocess.run([sys.executable, "-m", "studio", "run", str(run_dir)], cwd=ROOT,
                                env={**os.environ, "PYTHONPATH": str(ROOT)}, capture_output=True, text=True,
                                timeout=60, check=False)
        assert time.time() - t0 < 30
        assert second.returncode == 2, second.stdout + second.stderr
        assert "another orchestrator" in second.stdout and f"pid {first.pid}" in second.stdout
        assert "Traceback" not in second.stderr
        assert (run_dir / "run.json").read_text() == meta  # the loser changed nothing
        # in-process: the same answer, as a RunResult
        res = orch(RunStore.open(run_dir), {}).run()
        assert res.status == "BLOCKED" and "another orchestrator" in res.reasons[0]
    finally:
        go.write_text("go")
        out, _ = first.communicate(timeout=60)
    assert "STATUS LOCKED" in out
    assert json.loads((tmp_path / "a_topic" / "status.json").read_text())["status"] == "LOCKED"
    assert calls(tmp_path / "a_topic").count("c") == 1


# ---------------------------------------------------------------- found along the way

def test_a_cost_line_torn_by_a_kill_does_not_stop_the_resume(tmp_path):
    st = RunStore.create("t", root=tmp_path)
    orch(st, {"stages": {"c": {"spend": 0.25}}}).run()
    with (st.dir / "costs.jsonl").open("a") as f:
        f.write('{"stage": "c", "agent": "c.call", "us')  # killed mid-append
    res = orch(st, {"stages": {"c": {"spend": 0.5}}}).run()
    assert res.status == "LOCKED" and res.spend["total"]["spent"] == 0.75
    rows = (st.dir / "costs.jsonl").read_text().splitlines()
    assert json.loads(rows[-1])["usd"] == 0.5  # the next row starts on its own line


def test_resuming_a_topic_without_overrides_keeps_the_runs_overrides(tmp_path, monkeypatch):
    """Before: `studio run "<topic>"` on an existing run rewrote its overrides to {}."""
    from studio.run import cli
    monkeypatch.setenv("STUDIO_RUNS_DIR", str(tmp_path))
    st = RunStore.create("a topic", root=tmp_path, overrides={"budget": {"total": 1.5}})
    monkeypatch.setattr("studio.run.pipeline.target_dag", dag)
    monkeypatch.setattr("studio.run.pipeline.STAGES", tuple(dag().order))
    assert cli.main(["a topic", "--to", "b"]) == 0
    assert st.meta()["overrides"] == {"budget": {"total": 1.5}}


def test_anthropic_credit_balance_error_is_budget_exhausted(slept):
    import anthropic
    import httpx2
    from tests.test_run_llm_policy import _claude
    req = httpx2.Request("POST", "https://api.anthropic.com/v1/messages")
    e = anthropic.BadRequestError("Your credit balance is too low to access the Anthropic API.",
                                  response=httpx2.Response(400, request=req), body=None)
    sent = []
    with pytest.raises(llm.ProviderCreditExhausted, match="credit exhausted"):
        _claude([e], sent).structured(system="s", prompt="p", schema=Ok, agent="x")
    assert len(sent) == 1 and slept == []  # not retried
