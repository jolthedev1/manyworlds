"""studio.run: the run store, the orchestrator (resume, keys, send-backs, budget, stubs) and the CLI. No spend:
every stage here is a fake."""

import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

from studio.run.contracts import Artifact, SendBack, StageOutput
from studio.run.orchestrator import DAG, Orchestrator
from studio.run.stage import Stage
from studio.run.store import RunLocked, RunStore

ROOT = Path(__file__).resolve().parents[1]
CALLS: list[str] = []


class TextOut(StageOutput):
    file: Artifact
    text: str = ""


class A(Stage):
    name = "a"
    output = TextOut

    def run(self, ctx):
        CALLS.append("a")
        f = ctx.work / "a.txt"
        f.write_text(ctx.overrides.get("say", "alpha"))
        return TextOut(file=ctx.artifact(f), text=f.read_text())


class B(Stage):
    name = "b"
    needs = {"a": TextOut}
    output = TextOut

    def run(self, ctx):
        CALLS.append("b")
        if os.environ.get("RUN_TEST_KILL_IN") == "b":
            os._exit(137)  # a container kill: no cleanup, no exception handler
        fixed = f" fixed{len(ctx.issues)}" if ctx.issues else ""
        f = ctx.work / "b.txt"
        f.write_text(ctx.inputs["a"].text.upper() + fixed)
        if ctx.ledger is not None and ctx.overrides.get("spend"):
            ctx.ledger.log(agent="b.call", usd=float(ctx.overrides["spend"]))
        return TextOut(file=ctx.artifact(f), text=f.read_text())


class C(Stage):
    name = "c"
    needs = {"b": TextOut}
    output = TextOut

    def run(self, ctx):
        CALLS.append("c")
        if os.environ.get("RUN_TEST_KILL_IN") == "c":
            os._exit(137)
        f = ctx.work / "c.txt"
        f.write_text(ctx.inputs["b"].text + "!")
        return TextOut(file=ctx.artifact(f), text=f.read_text())


class Check(Stage):
    """A QC stage: complains (routed to b) until b's text says it was fixed, or always with mode=always."""
    name = "qc"
    needs = {"c": TextOut}
    output = StageOutput

    def run(self, ctx):
        CALLS.append("qc")
        mode = ctx.overrides.get("mode", "fixable")
        text = ctx.inputs["c"].text
        if mode in ("always", "escalate") or (mode == "fixable" and "fixed" not in text):
            msg = f"b shouts ({len(CALLS)})" if mode == "escalate" else "b shouts"
            return StageOutput(issues=[SendBack(check="shout", severity="major", message=msg, send_back_to="b",
                                                best_effort=bool(ctx.overrides.get("best_effort"))),
                                       SendBack(check="tone", severity="advisory", message="report only",
                                                send_back_to="a")])
        return StageOutput()


def dag():
    return DAG([A(), B(), C(), Check()])


@pytest.fixture(autouse=True)
def _clean(monkeypatch):
    CALLS.clear()
    monkeypatch.delenv("RUN_TEST_KILL_IN", raising=False)


def run(tmp_path, ov=None, **kw):
    st = RunStore.create("a topic", root=tmp_path, overrides=ov or {})
    return Orchestrator(dag(), st, ov or {}, say=lambda *_: None).run(**kw), st


def test_a_clean_run_locks_and_a_rerun_skips_everything(tmp_path):
    ov = {"stages": {"qc": {"mode": "never"}}}
    res, st = run(tmp_path, ov)
    assert res.status == "LOCKED" and CALLS == ["a", "b", "c", "qc"]
    assert (st.dir / "STATUS.md").read_text().startswith("# STATUS: LOCKED")
    CALLS.clear()
    res, _ = run(tmp_path, ov)
    assert res.status == "LOCKED" and CALLS == []
    assert {r["state"] for r in res.table} == {"cached"}


def test_resume_after_a_container_kill(tmp_path):
    """Kill the process inside stage c (os._exit, as a container restart does); the rerun skips a and b."""
    code = ("import sys; sys.path.insert(0, %r); from tests.test_run_orchestrator import dag;"
            "from studio.run.store import RunStore; from studio.run.orchestrator import Orchestrator;"
            "st = RunStore.create('a topic', root=%r, overrides={'stages': {'qc': {'mode': 'never'}}});"
            "Orchestrator(dag(), st, say=print).run()") % (str(ROOT), str(tmp_path))
    p = subprocess.run([sys.executable, "-c", code], env={**os.environ, "RUN_TEST_KILL_IN": "c"},
                       capture_output=True, text=True, check=False)
    assert p.returncode == 137, p.stderr
    st = RunStore.open(tmp_path / "a_topic")
    assert st.record("a") and st.record("b") and st.record("c") is None
    assert [e["event"] for e in st.events()][-1] == "start"  # died mid-stage: no finish, no half output
    res = Orchestrator(dag(), st, say=lambda *_: None).run()
    assert res.status == "LOCKED" and CALLS == ["c", "qc"]
    assert (st.stage_dir("c") / "work" / "c.txt").read_text() == "ALPHA!"


def test_a_changed_input_reruns_that_stage_and_everything_downstream(tmp_path):
    run(tmp_path, {"stages": {"qc": {"mode": "never"}}})
    CALLS.clear()
    res, _ = run(tmp_path, {"stages": {"qc": {"mode": "never"}, "a": {"say": "beta"}}})
    assert res.status == "LOCKED" and CALLS == ["a", "b", "c", "qc"]


def test_an_edited_artifact_is_detected_and_its_stage_reruns(tmp_path):
    ov = {"stages": {"qc": {"mode": "never"}}}
    _, st = run(tmp_path, ov)
    CALLS.clear()
    (st.stage_dir("b") / "work" / "b.txt").write_text("tampered")
    res, _ = run(tmp_path, ov)
    assert CALLS == ["b"] and res.status == "LOCKED"  # b's output is identical again, so c and qc stay cached


def test_from_reruns_a_stage_and_its_descendants(tmp_path):
    ov = {"stages": {"qc": {"mode": "never"}}}
    run(tmp_path, ov)
    CALLS.clear()
    res, st = run(tmp_path, ov, from_stage="c")
    assert CALLS == ["c", "qc"] and res.status == "LOCKED"
    assert list((st.stage_dir("c") / "history").glob("output-*.json"))


def test_qc_send_back_reruns_the_owner_with_the_issue_and_locks(tmp_path):
    res, st = run(tmp_path, {})
    assert res.status == "LOCKED"
    assert CALLS == ["a", "b", "c", "qc", "b", "c", "qc"]  # a stays cached; advisory issue not routed
    sb = st.sendbacks()
    assert sb["iterations"] == 1 and [i["check"] for i in sb["stages"]["b"]] == ["shout"]
    assert "a" not in sb["stages"]
    assert (st.stage_dir("c") / "work" / "c.txt").read_text() == "ALPHA fixed1!"
    assert any(e["event"] == "send_back" and e["to"] == ["b"] for e in st.events())
    CALLS.clear()
    assert run(tmp_path, {})[0].status == "LOCKED" and CALLS == []  # the repaired run resumes as done


def test_send_backs_are_bounded_then_the_run_needs_repair(tmp_path):
    res, st = run(tmp_path, {"max_iterations": 2, "stages": {"qc": {"mode": "escalate"}}})
    assert res.status == "NEEDS_REPAIR" and res.exit_code == 3
    assert CALLS.count("b") == 3 and CALLS.count("qc") == 3  # two send-back rounds, then the limit
    assert st.sendbacks()["iterations"] == 2 and "limit 2" in res.reasons[0]
    assert any("b shouts" in r for r in res.reasons)


def test_a_best_effort_issue_that_survives_its_send_back_becomes_a_warning(tmp_path):
    """Was: too few real pictures (the planner had already used plates and the diagram instead) stopped a whole
    video NEEDS_REPAIR once sourcing could find no more. A best-effort issue gets its send-back; if it survives, the
    run goes on and the issue is reported."""
    res, st = run(tmp_path, {"max_iterations": 5, "stages": {"qc": {"mode": "always", "best_effort": True}}})
    assert res.status == "LOCKED", res.reasons
    assert CALLS.count("b") == 2 and st.sendbacks()["iterations"] == 1  # it still got its one send-back
    assert any(r.startswith("WARNING (best effort") and "b shouts" in r for r in res.reasons)
    assert any(e["event"] == "accepted" for e in st.events())


def test_a_best_effort_issue_at_the_iteration_limit_becomes_a_warning(tmp_path):
    res, st = run(tmp_path, {"max_iterations": 1, "stages": {"qc": {"mode": "escalate", "best_effort": True}}})
    assert res.status == "LOCKED" and any(r.startswith("WARNING (best effort") for r in res.reasons), res.reasons


def test_an_issue_that_survives_its_send_back_is_not_retried(tmp_path):
    res, st = run(tmp_path, {"max_iterations": 5, "stages": {"qc": {"mode": "always"}}})
    assert res.status == "NEEDS_REPAIR" and "survived their send-back" in res.reasons[0]
    assert CALLS.count("b") == 2 and CALLS.count("qc") == 2 and st.sendbacks()["iterations"] == 1


def test_no_send_back_once_the_budget_is_spent(tmp_path):
    ov = {"budget": {"total": 0.5}, "stages": {"b": {"spend": 0.6}}}
    res, _ = run(tmp_path, ov)
    assert res.status == "BUDGET_EXHAUSTED" and res.exit_code == 4
    assert CALLS == ["a", "b", "c", "qc"]


def test_a_paid_stage_is_refused_when_its_budget_is_spent(tmp_path):
    class Paid(C):
        paid = True
    st = RunStore.create("t", root=tmp_path)
    st.dir.joinpath("costs.jsonl").write_text(json.dumps({"stage": "c", "agent": "c.x", "usd": 9.0}) + "\n")
    res = Orchestrator(DAG([A(), B(), Paid(), Check()]), st, {}, say=lambda *_: None).run()
    assert res.status == "BUDGET_EXHAUSTED" and "c: budget spent" in res.reasons[0] and "c" not in CALLS


def test_a_stub_blocks_with_its_contract_unless_its_output_is_provided(tmp_path):
    class Planner(Stage):
        name = "b"
        needs = {"a": TextOut}
        output = TextOut
        contract = "ShotPlan from words, facts and assets"
    st = RunStore.create("t", root=tmp_path)
    d = DAG([A(), Planner(), C(), Check()])
    res = Orchestrator(d, st, {}, say=lambda *_: None).run()
    assert res.status == "BLOCKED" and "not built yet" in res.reasons[0] and "ShotPlan" in res.reasons[0]
    hand = tmp_path / "hand.txt"
    hand.write_text("HAND MADE fixed")
    ov = {"stages": {"b": {"provide": {"file": str(hand), "text": "HAND MADE fixed"}}}}
    CALLS.clear()
    res = Orchestrator(d, st, ov, say=lambda *_: None).run()
    assert res.status == "LOCKED" and CALLS == ["c", "qc"]  # a is upstream of a provided stage: not needed
    assert st.record("b")["provided"] is True


def test_a_send_back_to_a_provided_stage_asks_the_person(tmp_path):
    hand = tmp_path / "hand.txt"
    hand.write_text("HAND")
    ov = {"stages": {"b": {"provide": {"file": str(hand), "text": "HAND"}}}}
    res, _ = run(tmp_path, ov)
    assert res.status == "NEEDS_REPAIR" and "provided by the overrides" in res.reasons[0]


def test_a_crash_blocks_with_the_traceback_and_a_fixed_rerun_resumes(tmp_path):
    class Flaky(C):
        def run(self, ctx):
            if not ctx.overrides.get("ok"):
                raise ValueError("bad frame")
            return super().run(ctx)
    st = RunStore.create("t", root=tmp_path)
    d = DAG([A(), B(), Flaky(), Check()])
    res = Orchestrator(d, st, {"stages": {"qc": {"mode": "never"}}}, say=lambda *_: None).run()
    assert res.status == "BLOCKED" and "crashed: ValueError: bad frame" in res.reasons[0]
    assert "Traceback" in (st.stage_dir("c") / "error.txt").read_text()
    CALLS.clear()
    res = Orchestrator(d, st, {"stages": {"qc": {"mode": "never"}, "c": {"ok": True}}}, say=lambda *_: None).run()
    assert res.status == "LOCKED" and CALLS == ["c", "qc"]


def test_targets_stop_early_with_ready(tmp_path):
    res, _ = run(tmp_path, {}, targets=["b"])
    assert res.status == "READY" and res.exit_code == 0 and CALLS == ["a", "b"]


def test_dag_checks_types_and_cycles():
    class Wrong(Stage):
        name = "w"
        needs = {"a": SendBackOut}
    with pytest.raises(TypeError):
        DAG([A(), Wrong()])

    class X(Stage):
        name = "x"
        needs = {"y": StageOutput}

    class Y(Stage):
        name = "y"
        needs = {"x": StageOutput}
    with pytest.raises(ValueError, match="cycle"):
        DAG([X(), Y()])


class SendBackOut(StageOutput):
    other: int = 0


def test_one_orchestrator_per_run(tmp_path):
    st = RunStore.create("t", root=tmp_path)
    with st.lock():
        with pytest.raises(RunLocked):
            with RunStore.open(st.dir).lock():
                pass


def test_runs_are_isolated(tmp_path):
    r1, s1 = run(tmp_path, {"stages": {"qc": {"mode": "never"}}})
    s2 = RunStore.create("another topic", root=tmp_path)
    Orchestrator(dag(), s2, {"stages": {"qc": {"mode": "never"}, "a": {"say": "x"}}}, say=lambda *_: None).run()
    assert (s1.stage_dir("a") / "work" / "a.txt").read_text() == "alpha"
    assert (s2.stage_dir("a") / "work" / "a.txt").read_text() == "x"


# ---------------------------------------------------------------- the target pipeline and the CLI

def test_target_dag_is_the_planned_pipeline():
    from studio.run.pipeline import STAGES
    assert STAGES == ("angle", "story", "factcheck", "tts", "sourcing", "plates", "diagram", "shots", "plan", "render",
                      "qc", "package")


def test_cli_runs_provided_stages_and_blocks_on_the_shot_planner_stub(tmp_path, monkeypatch, capsys):
    from studio.run import cli
    monkeypatch.setenv("STUDIO_RUNS_DIR", str(tmp_path / "runs"))
    script = tmp_path / "final.txt"
    script.write_text("One sentence. Another.\n\nA second paragraph.")
    wav, words = tmp_path / "vo.wav", tmp_path / "words.json"
    wav.write_bytes(b"RIFF")
    words.write_text(json.dumps({"audio_file": "vo.wav", "duration": 2.0, "words": [], "method": "test"}))
    ov = {"stages": {"story": {"provide": {"script": str(script), "title": "T", "engine": "provided"}},
                     "tts": {"provide": {"vo": str(wav), "words": str(words), "duration": 2.0}},
                     "sourcing": {"provide": {}}, "diagram": {"provide": {}}}}
    f = tmp_path / "ov.json"
    f.write_text(json.dumps(ov))
    code = cli.main(["a topic", "--overrides", str(f), "--to", "shots"])
    out = capsys.readouterr().out
    # the shot planner is built: with no word timings it stops with a reason instead of a plan
    assert code == 2 and "STATUS: BLOCKED" in out and "shots: no word timings" in out
    run_dir = tmp_path / "runs" / "a_topic"
    assert cli.main([str(run_dir), "--status"]) == 2
    assert "| story | provided |" in capsys.readouterr().out


def test_script_to_directed_bridges_final_txt_to_the_voice_stage():
    from studio.run.pipeline import script_to_directed
    ds = script_to_directed("First line. Second line?\n\n# heading\n\nThird para!", "T", "v1")
    assert [len(s.lines) for s in ds.sections] == [2, 1] and ds.sections[0].lines[1].text == "Second line?"


def test_status_md_shows_what_each_stage_noted(tmp_path):
    """Was: a stage's notes (the packaging decision, the planner's leftover lint) were only in its JSON, so the
    salad-oil run's 155 unresolved shot-plan findings never reached the person reading STATUS.md."""
    res, st = run(tmp_path, {"stages": {"qc": {"mode": "never"}}})
    from studio.run.orchestrator import render_status
    s = render_status({"status": "LOCKED", "stage": "qc", "reasons": [], "stages": [],
                       "notes": {"shots": ["157 shots; lint majors 155"]}})
    assert "Stage notes:" in s and "**shots**: 157 shots; lint majors 155" in s
    assert "Stage notes:" not in render_status({"status": "LOCKED", "stage": "qc", "reasons": [], "stages": []})
