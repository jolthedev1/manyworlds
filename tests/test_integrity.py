"""The structural audit's tests (docs/audit/INTEGRITY_2026-12.md): each proves one finding and guards its fix.

No network, no spend: the Story Engine runs on the scripted model answers of tests/test_story_engine.py, the fact
gate and the voice are stubs or espeak, and every other stage here is a fake.
"""
from __future__ import annotations

import importlib.util
import json
import shutil
from pathlib import Path

import numpy as np
import pytest

from studio.run import pipeline as P
from studio.run import story_v4 as SV
from studio.run.contracts import (AngleOut, Artifact, FactGateOut, PlanOut, SourcingOut, StageOutput,
                                  StoryOut, VoiceOut)
from studio.run.orchestrator import DAG, Orchestrator, key_dump
from studio.run.stage import Stage, StageContext, StageFailed
from studio.run.store import RunStore

ROOT = Path(__file__).resolve().parents[1]
EP02 = ROOT / "examples/ep02_aairpass/script_lab"
needs_espeak = pytest.mark.skipif(not (shutil.which("espeak-ng") or shutil.which("espeak")), reason="needs espeak")


def _story_tests():
    spec = importlib.util.spec_from_file_location("_tse", ROOT / "tests" / "test_story_engine.py")
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


@pytest.fixture(autouse=True)
def no_network(monkeypatch):
    """No test here may reach a provider (a diagram draft once did, and paid, before this guard)."""
    import socket

    def refuse(*a, **k):
        raise OSError("network disabled (tests/test_integrity.py)")
    for obj, name in ((socket.socket, "connect"), (socket.socket, "connect_ex"), (socket, "create_connection"),
                      (socket, "getaddrinfo")):
        monkeypatch.setattr(obj, name, refuse)


def ctx_for(tmp_path, stage="x", inputs=None, overrides=None, issues=None, ledger=None) -> StageContext:
    w = tmp_path / "stages" / stage / "work"
    w.mkdir(parents=True, exist_ok=True)
    return StageContext(run_dir=tmp_path, stage=stage, work=w, inputs=inputs or {}, overrides=overrides or {},
                        issues=issues or [], ledger=ledger, say=lambda *_: None)


# ---------------------------------------------------------------- 1. the orchestrator writes with Story Engine v4

@pytest.fixture
def v4(tmp_path, monkeypatch):
    """The v4 engine on scripted answers (each call costs $0.001 so the ledger plumbing is visible), its fact gate a
    stub that LOCKS with the gate edits the story-engine tests use."""
    T = _story_tests()
    from studio.story.client import ScriptedLLM
    monkeypatch.setattr(SV, "CLIENT_FACTORY", lambda ledger, out, roles: ScriptedLLM(T._fake_world(), ledger=ledger,
                                                                                    usd_per_call=0.001))
    gates = []

    def gate(out, sp, dp, eng):
        gates.append(sp)
        return {"status": "LOCKED", "blockers": [], "counts": {"claims": 3}, "edits": [dict(e) for e in T.GATE_EDITS]}
    monkeypatch.setattr(SV, "GATE_FN", gate)
    champ = tmp_path / "champion.txt"
    champ.write_text("The airline sold a pass. It ended.")
    story = {"facts": str(EP02 / "facts.md"), "verified": str(EP02 / "facts_verified.md"),
             "fixes": str(EP02 / "script_fixes.md"), "protagonist": "Steven Rothstein", "words": "100-400",
             "title": "The Man Who Bought Forever", "champion": str(champ), "no_preflight": True,
             "qual_cache": str(tmp_path / "qual.json"), "champions": str(tmp_path / "champions.json")}
    return {"story": story, "gates": gates}


def v4_overrides(v4, **stages) -> dict:
    ov = {"budget": {"total": 10.0},
          "stages": {"angle": {"brief": "Angle: the man who bought forever.", "title": "The Man Who Bought Forever"},
                     "story": dict(v4["story"])}}
    ov["stages"].update(stages)
    return ov


def test_studio_run_writes_the_script_with_story_engine_v4_by_default(tmp_path, v4):
    """Was: Story.run looked for studio.story.engine.run_story, which never existed, so every `studio run` script
    came from script_engine without a word said. Now the default is the v4 engine through run.story_v4."""
    ov = v4_overrides(v4)
    assert "engine" not in ov["stages"]["story"]  # the default, not a choice
    store = RunStore.create("forever", root=tmp_path / "runs", overrides=ov)
    res = Orchestrator(P.target_dag(), store, ov, say=lambda *_: None).run(targets=["factcheck"])
    assert res.status == "READY", res.reasons
    story = StoryOut.model_validate(store.record("story")["output"])
    assert story.engine == "story_v4" and story.status == "READY" and not story.fallbacks
    from studio.story.schemas import DirectedScriptV4
    ds = DirectedScriptV4.model_validate_json(story.directed.resolve(store.dir).read_text())
    assert SV.same_text(SV.directed_text(story.directed.resolve(store.dir)), story.script.resolve(store.dir).read_text())
    assert ds.sentences and story.words > 100
    assert "American called its lawyers" in story.script.resolve(store.dir).read_text()  # the fact patch went in
    # the engine's gate ran once, on the final narration; the factcheck stage accepted it for that exact text
    assert len(v4["gates"]) == 1
    gate = FactGateOut.model_validate(store.record("factcheck")["output"])
    assert gate.locked and gate.by == "story_v4" and gate.script == story.script
    # money: every engine call is in the run's ledger under `story`, so the run's caps bound the engine
    rows = [json.loads(x) for x in (store.dir / "costs.jsonl").read_text().splitlines()]
    assert rows and all(r["stage"] == "story" for r in rows)
    eng_rows = (store.dir / Path(story.script.path).parent / "costs.jsonl").read_text().splitlines()
    assert len(rows) == len(eng_rows) and abs(sum(r["usd"] for r in rows) - 0.001 * len(rows)) < 1e-6
    assert not [e for e in store.events() if e["event"] == "fallback"]
    # the champion registry the engine updates on LOCKED is the run's, never the repo's
    assert (tmp_path / "champions.json").exists()
    # and that write is not an input: a resume reruns nothing (it re-paid the whole engine before)
    res2 = Orchestrator(P.target_dag(), RunStore.open(store.dir), ov, say=lambda *_: None).run(targets=["factcheck"])
    assert {r["stage"]: r["state"] for r in res2.table if r["state"] != "pending"} == \
        {"angle": "cached", "story": "cached", "factcheck": "cached"}


@needs_espeak
def test_the_voice_records_the_directed_v4_script_the_gate_locked(tmp_path, v4, monkeypatch):
    monkeypatch.setenv("STUDIO_TTS", "espeak")
    ov = v4_overrides(v4)
    store = RunStore.create("forever", root=tmp_path / "runs", overrides=ov)
    res = Orchestrator(P.target_dag(), store, ov, say=lambda *_: None).run(targets=["tts"])
    assert res.status == "READY", res.reasons
    from studio.schemas.voice import WordAlignment
    voice = VoiceOut.model_validate(store.record("tts")["output"])
    words = WordAlignment.model_validate_json(voice.words.resolve(store.dir).read_text())
    story = StoryOut.model_validate(store.record("story")["output"])
    said = story.script.resolve(store.dir).read_text().split()
    assert abs(len(words.words) - len(said)) <= 3, (len(words.words), len(said))


def test_a_story_engine_that_cannot_load_blocks_unless_a_fallback_is_allowed(tmp_path, v4, monkeypatch):
    """A silent fallback is now loud: BLOCKED by default; allowed, it is in the output, events.jsonl and status."""
    import builtins
    real_import = builtins.__import__

    def no_v4(name, *a, **k):
        if name == "story_v4" or name.endswith("run.story_v4"):
            raise ImportError("v4 broken for the test")
        return real_import(name, *a, **k)
    monkeypatch.setattr(builtins, "__import__", no_v4)
    monkeypatch.setattr(P.Story, "script_engine", staticmethod(
        lambda ctx, angle: StoryOut(engine="script_engine", script=ctx.artifact(P._placeholder(ctx.work)))))
    ov = v4_overrides(v4)
    store = RunStore.create("forever", root=tmp_path / "a", overrides=ov)
    res = Orchestrator(P.target_dag(), store, ov, say=lambda *_: None).run(targets=["story"])
    assert res.status == "BLOCKED" and "no fallback allowed" in res.reasons[0], res.reasons

    ov = v4_overrides(v4)
    ov["stages"]["story"] |= {"fallback": "script_engine", "allow_fallback": True}
    store = RunStore.create("forever", root=tmp_path / "b", overrides=ov)
    res = Orchestrator(P.target_dag(), store, ov, say=lambda *_: None).run(targets=["story"])
    assert res.status == "READY", res.reasons
    out = StoryOut.model_validate(store.record("story")["output"])
    assert out.engine == "script_engine" and "could not be loaded" in out.fallbacks[0]
    assert [e["event"] for e in store.events() if e["event"] == "fallback"] == ["fallback", "fallback"]
    st = json.loads((store.dir / "status.json").read_text())
    assert "story" in st["fallbacks"] and "FALLBACK in story" in (store.dir / "STATUS.md").read_text()


def test_an_unknown_engine_name_is_refused(tmp_path):
    ctx = ctx_for(tmp_path, "story", {"angle": AngleOut(topic="t", brief="b")}, {"engine": "v5"})
    with pytest.raises(StageFailed, match="unknown engine"):
        P.Story().run(ctx)


def test_story_key_carries_the_engine_models(monkeypatch):
    """Was: the story stage's key held STUDIO_PIPELINE_LLM only; changing a v4 role's model reused the old script."""
    a = P.Story().config()
    monkeypatch.setenv("STUDIO_STORY_MODEL_LEAD", "other/model")
    assert P.Story().config() != a


def test_a_send_back_reruns_the_engine_in_a_directory_keyed_by_its_notes(tmp_path, v4):
    """The engine's checkpoints are named, not keyed (02_material, 08_author_draft...): a rerun with the fact
    gate's blockers in the same directory would replay the old draft. Notes get their own directory and reach the
    engine as fixes (compiled into hard rules)."""
    from studio.run.contracts import SendBack
    ang = AngleOut(topic="forever", brief="b", title="The Man Who Bought Forever")
    issue = SendBack(check="factcheck", severity="blocker", message="the pass cost $250,000, not $350,000",
                     send_back_to="story")
    from studio.script_engine.runtime import StageLedger
    led = StageLedger(tmp_path / "costs.jsonl", {}, 10.0)
    c1 = ctx_for(tmp_path, "story", {"angle": ang}, dict(v4["story"]), ledger=led)
    o1 = SV.run_story(c1, ang)
    c2 = ctx_for(tmp_path, "story", {"angle": ang}, dict(v4["story"]), issues=[issue], ledger=led)
    o2 = SV.run_story(c2, ang)
    assert o1.script.path != o2.script.path and "/engine/" in o1.script.path
    fixes = (tmp_path / Path(o2.script.path).parent / "sendback_fixes.md").read_text()
    assert "$250,000" in fixes


def test_new_facts_rerun_the_engine_instead_of_replaying_its_checkpoints(tmp_path, v4):
    """The engine's checkpoint names do not carry its inputs: the same directory with an edited facts file would
    replay the old material, design and draft. The directory is keyed by every input."""
    ang = AngleOut(topic="forever", brief="b", title="The Man Who Bought Forever")
    from studio.script_engine.runtime import StageLedger
    led = StageLedger(tmp_path / "costs.jsonl", {}, 10.0)
    f = tmp_path / "facts.md"
    f.write_text((EP02 / "facts.md").read_text())
    o1 = SV.run_story(ctx_for(tmp_path, "story", {"angle": ang}, dict(v4["story"], facts=str(f)), ledger=led), ang)
    f.write_text((EP02 / "facts.md").read_text() + "\n")
    o2 = SV.run_story(ctx_for(tmp_path, "story", {"angle": ang}, dict(v4["story"], facts=str(f)), ledger=led), ang)
    assert Path(o1.script.path).parent != Path(o2.script.path).parent


def test_engine_ledger_never_has_more_headroom_than_the_run(tmp_path):
    from studio.script_engine.runtime import StageLedger
    from studio.story.models import MODES
    run = StageLedger(tmp_path / "run.jsonl", {"story": 2.0}, 6.0)
    eng = SV.engine_ledger(tmp_path / "e", MODES["lean"], run)
    assert eng.total_cap == 2.0 and abs(sum(eng.caps.values()) - 2.0) < 0.02  # caps scaled to the run's story cap
    eng.log(agent="draft.author", model="m", usd=1.5)
    assert run.spent("story") == 1.5 and eng.remaining("revise") <= 0.5


# ---------------------------------------------------------------- 2. the fact gate

def _story_files(tmp_path, text="One. Two.", directed=False) -> StoryOut:
    w = tmp_path / "stages" / "story" / "work"
    w.mkdir(parents=True, exist_ok=True)
    (w / "final.txt").write_text(text + "\n")
    out = StoryOut(engine="script_engine", script=Artifact.of(w / "final.txt", tmp_path))
    return out


def test_the_fact_gate_runs_in_a_directory_keyed_by_the_text_it_checks(tmp_path, monkeypatch):
    """Was: run_gate always ran in stages/factcheck/work, whose checkpoints (01_claims, 04_judge...) are named, not
    keyed: after a send-back the gate replayed the OLD script's claims and verdicts against the new script."""
    import studio.factcheck.__main__ as FM
    seen = []

    class Rep:
        locked, counts, blockers, incomplete, status, edits = True, {}, [], [], "LOCKED", []

    def run_gate(out, *a, **k):
        seen.append(out)
        return Rep()
    monkeypatch.setattr(FM, "run_gate", run_gate)
    monkeypatch.setattr(P, "_script_engine", lambda ctx: (None, None, None))
    for text in ("The penny cost four cents.", "The penny cost two cents."):
        s = _story_files(tmp_path, text)
        P.FactGate().run(ctx_for(tmp_path, "factcheck", {"story": s}))
    assert len(seen) == 2 and seen[0] != seen[1]


def test_the_engines_gate_is_accepted_only_for_the_exact_text_it_checked(tmp_path, monkeypatch):
    import studio.factcheck.__main__ as FM
    calls = []

    class Rep:
        locked, counts, blockers, incomplete, status, edits = True, {}, [], [], "LOCKED", []
    monkeypatch.setattr(FM, "run_gate", lambda out, *a, **k: calls.append(out) or Rep())
    monkeypatch.setattr(P, "_script_engine", lambda ctx: (None, None, None))
    s = _story_files(tmp_path, "The penny cost four cents.")
    g = tmp_path / "gate.json"
    g.write_text(json.dumps({"status": "LOCKED", "script_sha": s.script.sha256, "counts": {"claims": 1}}))
    s.gate = Artifact.of(g, tmp_path)
    out = P.FactGate().run(ctx_for(tmp_path, "factcheck", {"story": s}))
    assert out.locked and out.by == "story_v4" and not calls
    g.write_text(json.dumps({"status": "LOCKED", "script_sha": "0" * 64}))  # for other text
    s.gate = Artifact.of(g, tmp_path)
    out = P.FactGate().run(ctx_for(tmp_path, "factcheck", {"story": s}))
    assert out.by == "factcheck" and len(calls) == 1
    g.write_text(json.dumps({"status": "BLOCKED", "script_sha": s.script.sha256, "blockers": ["F07 is wrong"]}))
    s.gate = Artifact.of(g, tmp_path)
    out = P.FactGate().run(ctx_for(tmp_path, "factcheck", {"story": s}))
    assert not out.locked and out.issues[0].send_back_to == "story" and "F07" in out.issues[0].message


def test_a_gate_that_changes_a_directed_script_sends_it_back_and_the_voice_refuses_drift(tmp_path, monkeypatch, v4):
    """Was: with a DirectedScriptV4 the voice recorded the directed text and ignored what the gate locked."""
    import studio.factcheck.__main__ as FM
    T = _story_tests()
    from studio.story.schemas import Architecture
    arch = Architecture.model_validate(T.arch_dict())
    ds = T.W.autodirect(T.script([("OPEN", [T.sent("The penny cost four cents.", ["+L1"])])], arch), arch)
    w = tmp_path / "stages" / "story" / "work"
    w.mkdir(parents=True, exist_ok=True)
    (w / "directed_script.json").write_text(ds.model_dump_json())
    (w / "final.txt").write_text("The penny cost four cents.\n")
    s = StoryOut(engine="story_v4", script=Artifact.of(w / "final.txt", tmp_path),
                 directed=Artifact.of(w / "directed_script.json", tmp_path))

    class Rep:
        locked, counts, blockers, incomplete, status = True, {}, [], [], "LOCKED"
        edits = [{"applied": True, "spoken_before": "The penny cost four cents.",
                  "spoken_after": "The penny cost 3.69 cents.", "why": "F01"}]

    def run_gate(out, *a, **k):
        (out / "final.txt").write_text("The penny cost 3.69 cents.\n")
        return Rep()
    monkeypatch.setattr(FM, "run_gate", run_gate)
    monkeypatch.setattr(P, "_script_engine", lambda ctx: (None, None, None))
    out = P.FactGate().run(ctx_for(tmp_path, "factcheck", {"story": s}))
    assert not out.locked and out.issues and out.issues[0].send_back_to == "story"
    assert "3.69" in out.issues[0].message
    # and the voice never records a directed script that differs from the locked text
    lf = tmp_path / "locked.txt"
    lf.write_text("The penny cost 3.69 cents.\n")
    gate = FactGateOut(locked=True, script=Artifact.of(lf, tmp_path))
    with pytest.raises(StageFailed, match="does not say what the fact gate locked"):
        P.Voice().run(ctx_for(tmp_path, "tts", {"story": s, "factcheck": gate}))


def test_tts_spend_reaches_the_run_ledger(tmp_path, monkeypatch):
    """Was: run_voice returned the narration's cost and the stage dropped it; paid TTS never counted."""
    import studio.agents.voice as AV
    import studio.providers as PR
    from studio.script_engine.runtime import StageLedger

    class R:
        cost_usd = 0.42
        qc = None

        class alignment:
            duration = 1.0

            @staticmethod
            def model_dump_json(indent=1):
                return "{}"

    def run_voice(ds, tts, work):
        (work / "vo.wav").write_bytes(b"RIFF")
        return R()
    monkeypatch.setattr(AV, "run_voice", run_voice)
    monkeypatch.setattr(PR, "tts_provider", lambda: None)
    s = _story_files(tmp_path, "One. Two.")
    led = StageLedger(tmp_path / "costs.jsonl", {}, 5.0)
    P.Voice().run(ctx_for(tmp_path, "tts", {"story": s, "factcheck": FactGateOut(locked=False, skipped="test")},
                          ledger=led))
    assert led.spent("tts") == 0.42


def test_voice_key_carries_the_voice_id(monkeypatch):
    a = P.Voice().config()
    monkeypatch.setenv("FISH_VOICE_ID", "another-voice")
    assert P.Voice().config() != a


# ---------------------------------------------------------------- 3. stale reuse

class FileOut(StageOutput):
    text: str = ""


class ReadsFile(Stage):
    name = "reads"
    output = FileOut

    def run(self, ctx):
        return FileOut(text=Path(ctx.overrides["facts"]).read_text())


def test_editing_a_file_an_override_names_reruns_the_stage(tmp_path):
    """Was: the key held the override's path string only: facts.md edited in place reused the old script."""
    f = tmp_path / "facts.md"
    f.write_text("v1")
    ov = {"stages": {"reads": {"facts": str(f)}}}
    st = RunStore.create("t", root=tmp_path / "runs", overrides=ov)
    Orchestrator(DAG([ReadsFile()]), st, ov, say=lambda *_: None).run()
    f.write_text("v2")
    res = Orchestrator(DAG([ReadsFile()]), RunStore.open(st.dir), ov, say=lambda *_: None).run()
    assert res.table[0]["state"] == "ran" and st.record("reads")["output"]["text"] == "v2"


def test_new_output_fields_leave_old_keys_alone():
    """A migration: outputs saved before `fallbacks` / `gate` / `by` existed keep their keys (no repaid stages)."""
    s = StoryOut(script=Artifact(path="x", sha256="0"))
    d = key_dump(s)
    assert "fallbacks" not in d and "gate" not in d
    assert "script" not in key_dump(FactGateOut()) and "by" not in key_dump(FactGateOut())
    assert "fallbacks" in key_dump(StageOutput(fallbacks=["x"]))


def _png(p: Path, v: int) -> None:
    from PIL import Image
    Image.fromarray(np.full((8, 8, 3), v, np.uint8)).save(p)


def _plan(tmp_path, refs=("real/a.png",)) -> PlanOut:
    pub = tmp_path / "public"
    (pub / "real").mkdir(parents=True, exist_ok=True)
    plan = tmp_path / "plan.json"
    plan.write_text(json.dumps({"fps": 30, "video_id": "v", "beats": [{"id": "b1", "src": r} for r in refs]}))
    return PlanOut(render_plan=Artifact.of(plan, tmp_path), public_dir=str(pub))


def test_render_key_sees_the_pictures_not_just_the_plan(tmp_path):
    """Was: PlanOut names the public dir but not its files; a re-sourced picture under the same name, same plan
    JSON, reused the old video."""
    plan = _plan(tmp_path)
    _png(tmp_path / "public/real/a.png", 10)
    k1 = P.Render().key_extra({"plan": plan}, tmp_path)
    _png(tmp_path / "public/real/a.png", 200)
    assert P.Render().key_extra({"plan": plan}, tmp_path) != k1


def test_render_refuses_a_plan_that_names_missing_media(tmp_path):
    plan = _plan(tmp_path, refs=("real/gone.png",))
    with pytest.raises(StageFailed, match="missing"):
        P.Render().run(ctx_for(tmp_path, "render", {"plan": plan}))


def test_diagram_resume_draft_is_keyed_by_the_beat_sheet(tmp_path, monkeypatch):
    """Was: draft_raw.json resumed whatever was drafted last, so a rewritten story repaired the OLD diagram."""
    import studio.diagrams as DG
    import studio.llm as L
    resumes = []

    def draft(beats, *, llm=None, resume=None, budget_usd=0.25):
        resumes.append(resume)
        return None, ["no"], {"raw": {"beats": beats[:20]}}
    monkeypatch.setattr(DG, "draft_spec", draft)
    monkeypatch.setattr(DG, "draft_story", draft)
    monkeypatch.setattr(L, "OpenRouterLLM", lambda **k: None)
    for text in ("# Beats v1", "# Beats v2"):
        b = tmp_path / "beats.md"
        b.write_text(text)
        s = StoryOut(script=Artifact.of(b, tmp_path), beats=Artifact.of(b, tmp_path))
        P.Diagram().run(ctx_for(tmp_path, "diagram", {"story": s}))
    assert resumes == [None, None, None, None]  # both formats, both beat sheets: nothing resumed across stories


def test_diagram_spend_is_logged_and_a_spec_that_breaks_layout_stops_there(tmp_path, monkeypatch):
    """Was: draft_spec calls llm._send itself, so its spend never reached the run's ledger (a live draft cost money
    the run reported as $0); and a spec with layout problems went out READY and crashed the shot planner."""
    import studio.diagrams as DG
    import studio.llm as L
    from studio.schemas.diagram import DiagramSpec
    from studio.script_engine.runtime import StageLedger
    spec = DiagramSpec.model_validate_json((ROOT / "fixtures/e2e/diagram.json").read_text())
    bad = lambda beats, **k: (spec, ["S4 price collides with audit"], {"usd": 0.07, "model": "m", "raw": {}})  # noqa: E731
    monkeypatch.setattr(DG, "draft_spec", bad)
    monkeypatch.setattr(DG, "draft_story", bad)
    monkeypatch.setattr(P, "_solved", lambda s, p: (s, p))  # the solver cannot clear a made-up problem
    monkeypatch.setattr(L, "OpenRouterLLM", lambda **k: None)
    b = tmp_path / "beats.md"
    b.write_text("# Beats")
    led = StageLedger(tmp_path / "costs.jsonl", {}, 5.0)
    s = StoryOut(script=Artifact.of(b, tmp_path), beats=Artifact.of(b, tmp_path))
    out = P.Diagram().run(ctx_for(tmp_path, "diagram", {"story": s}, ledger=led))
    assert abs(led.spent("diagram") - 0.14) < 1e-9  # both paths tried, both paid for
    assert out.status == "NEEDS_REPAIR" and "collides" in " ".join(out.reasons)


def test_diagram_drafts_the_story_first_and_falls_back_to_a_spec(tmp_path, monkeypatch):
    """The model writing coordinates (draft_spec) left 4 layout rules broken on the salad-oil run and stopped the
    video at the diagram; the story path (code does the geometry) passed every rule. Story first; the spec path only
    when the story is not clean; the cleaner draft wins."""
    import studio.diagrams as DG
    import studio.llm as L
    from studio.schemas.diagram import DiagramSpec
    spec = DiagramSpec.model_validate_json((ROOT / "fixtures/e2e/diagram.json").read_text())
    calls = []
    monkeypatch.setattr(DG, "draft_story", lambda b, **k: (calls.append("story"), (spec, [], {"usd": 0.1}))[1])
    monkeypatch.setattr(DG, "draft_spec", lambda b, **k: (calls.append("spec"), (spec, [], {"usd": 0.1}))[1])
    monkeypatch.setattr(L, "OpenRouterLLM", lambda **k: None)
    b = tmp_path / "beats.md"
    b.write_text("# Beats")
    s = StoryOut(script=Artifact.of(b, tmp_path), beats=Artifact.of(b, tmp_path))
    out = P.Diagram().run(ctx_for(tmp_path, "diagram", {"story": s}))
    assert calls == ["story"] and out.spec is not None and out.status != "NEEDS_REPAIR"
    # a story that fails to draft (provider error) falls back to the spec path
    calls.clear()

    def boom(b, **k):
        calls.append("story")
        raise RuntimeError("provider down")
    monkeypatch.setattr(DG, "draft_story", boom)
    out = P.Diagram().run(ctx_for(tmp_path, "diagram", {"story": s}))
    assert calls == ["story", "spec"] and out.spec is not None
    assert any("story draft failed" in n for n in out.notes)


# ---------------------------------------------------------------- 4. rights

def test_nothing_is_packaged_with_an_unledgered_picture(tmp_path):
    """Was: the package stage copied the MP4 whatever the plan put on screen; a picture with no rights-ledger
    entry (or a 'lead' licence) reached the publish folder."""
    plan = _plan(tmp_path, refs=("real/a.png", "real/b.png"))
    _png(tmp_path / "public/real/a.png", 1)
    _png(tmp_path / "public/real/b.png", 2)
    led = tmp_path / "ledger.json"
    led.write_text(json.dumps([{"id": "1", "video_id": "v", "asset_uri": "real/a.png", "source_name": "x", "source_url": "https://commons.wikimedia.org/x", "attribution_text": "x",
                                "license_type": "public_domain", "license_status": "confirmed"}]))
    src = SourcingOut(ledger=Artifact.of(led, tmp_path))
    ctx = ctx_for(tmp_path, "package", {"plan": plan, "sourcing": src})
    bad = P.rights_problems(ctx, plan, None, src)
    assert bad == ["real/b.png: on screen or on the soundtrack with no rights-ledger entry"]
    led.write_text(json.dumps([{"id": "1", "video_id": "v", "asset_uri": "real/a.png", "source_name": "x", "source_url": "https://commons.wikimedia.org/x", "attribution_text": "x",
                                "license_type": "public_domain", "license_status": "lead"},
                               {"id": "2", "video_id": "v", "asset_uri": "real/b.png", "source_name": "x", "source_url": "https://commons.wikimedia.org/x", "attribution_text": "x",
                                "license_type": "public_domain", "license_status": "confirmed"}]))
    src = SourcingOut(ledger=Artifact.of(led, tmp_path))
    bad = P.rights_problems(ctx, plan, None, src)
    assert any("not confirmed" in b for b in bad) and any(b.startswith("real/a.png") for b in bad)


# ---------------------------------------------------------------- 5. the make pipeline's money

def test_make_room_spend_reaches_the_run_ledger(tmp_path):
    """Was: the room's model calls went to studio.db only and the Story Engine kept its own costs.jsonl: the make
    run's ledger (and its budget) saw $0 for the whole writers' room."""
    from studio.run.make_pipeline import TeeCosts, forward_costs
    from studio.script_engine.runtime import StageLedger
    run = StageLedger(tmp_path / "run.jsonl", {}, 10.0)
    sink = []

    class DB:
        def log(self, **kw):
            sink.append(kw)
    TeeCosts(DB(), run, "room").log(agent="ideator", provider="p", model="m", unit="tok", quantity=1, usd=0.2)
    assert sink and run.spent("room") == 0.2
    eng = tmp_path / "costs.jsonl"
    eng.write_text(json.dumps({"stage": "draft", "agent": "draft.author", "usd": 1.0}) + "\n")
    assert forward_costs(eng, run, tmp_path, "room.story") == 1
    assert forward_costs(eng, run, tmp_path, "room.story") == 0  # a rerun copies only new rows
    assert run.spent("room") == 1.2


# ---------------------------------------------------------------- 6. the default path, topic to package, offline

@needs_espeak
def test_the_default_path_runs_topic_to_package_on_story_engine_v4(tmp_path, v4, monkeypatch):
    """The golden e2e (tests/test_e2e_golden.py) pins engine=script_engine to its cassette. This is the same offline
    run on the DEFAULT engine: the v4 directed script feeds the voice, the shot planner, the plan, the render (stub
    runner), QC and the package, every contract validating on the way."""
    import functools
    import importlib
    E = importlib.import_module("tests.test_e2e_golden") if (ROOT / "tests" / "__init__.py").exists() else None
    if E is None:
        spec = importlib.util.spec_from_file_location("_e2e", ROOT / "tests" / "test_e2e_golden.py")
        E = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(E)
    if not (shutil.which("ffmpeg") and shutil.which("ffprobe")):
        pytest.skip("needs ffmpeg")
    for k, v in {"STUDIO_TTS": "espeak", "STUDIO_ALIGNER": "provider", "STUDIO_SOURCING_HTTP": "replay",
                 "STUDIO_SOURCING_CASSETTES": str(E.FX / "http"), "STUDIO_SOURCING_VISION_USD": "0",
                 "STUDIO_CACHE_DIR": str(tmp_path / "cache"), "STUDIO_RUNS_DIR": str(tmp_path / "runs")}.items():
        monkeypatch.setenv(k, v)
    from studio.planner import embed
    monkeypatch.setattr(embed, "_clip", lambda: (_ for _ in ()).throw(RuntimeError("offline")))
    from studio.run import segments
    monkeypatch.setattr(segments, "render_segmented", functools.partial(segments.render_segmented, runner=E.stub_runner))
    ov = v4_overrides(v4, sourcing={"needs": str(E.FX / "needs.yaml")}, plan={"score": False},
                      qc={"ignore": E.PIXEL_CHECKS}, diagram={"provide": {}})
    store = RunStore.create("forever", root=tmp_path / "runs", overrides=ov)
    res = Orchestrator(P.target_dag(), store, ov, say=lambda *_: None).run()
    table = {r["stage"]: r["state"] for r in res.table}
    assert StoryOut.model_validate(store.record("story")["output"]).engine == "story_v4"
    assert json.loads((store.dir / "status.json").read_text())["fact_gate"]["state"] == "LOCKED"
    # the shot planner read the DirectedScriptV4 (sentences re-timed to the voice) into a valid ShotPlan
    from studio.run.contracts import ShotPlan, ShotPlanOut
    shots = ShotPlanOut.model_validate(store.record("shots")["output"])
    assert ShotPlan.model_validate_json(shots.plan.resolve(store.dir).read_text()).shots
    if res.status != "LOCKED":
        # this fixture's story (ep02, ~70 s) runs on the penny episode's eight pictures: the planner may ask
        # sourcing for more, which the recorded API cannot give. That, and only that, may stop it.
        assert res.status == "NEEDS_REPAIR" and all("asset_scarcity" in r or "survived" in r for r in res.reasons), \
            (res.reasons, table)
    else:
        assert table["package"] == "ran"


def test_with_no_facts_given_the_script_engines_research_feeds_the_story_engine(tmp_path, v4, monkeypatch):
    """No `facts` override: the research step alone (not the old drafting loop) writes the FactBase the engine
    reads, keyed by topic + brief, on the e2e cassette (offline)."""
    from fixtures.e2e import make_fixture as F
    fx = ROOT / "fixtures" / "e2e" / "cassette"
    monkeypatch.setenv("STUDIO_PIPELINE_LLM", f"replay:{fx}")
    monkeypatch.setenv("STUDIO_PIPELINE_SEARCH", f"replay:{fx}")
    ang = AngleOut(topic=F.TOPIC, brief=F.BRIEF, title="The Coin That Loses Money")
    from studio.script_engine.author import FactBase
    from studio.script_engine.runtime import StageLedger
    led = StageLedger(tmp_path / "costs.jsonl", {}, 10.0)
    ov = {k: v for k, v in v4["story"].items() if k not in ("facts", "verified", "fixes", "protagonist")}
    out = SV.run_story(ctx_for(tmp_path, "story", {"angle": ang}, dict(ov, models=F.ROLES), ledger=led), ang)
    research = list((tmp_path / "stages/story/work/research").glob("*/facts.json"))
    assert len(research) == 1
    fb = FactBase.model_validate_json(research[0].read_text())
    assert {f.id for f in fb.facts} >= {"F01", "F02"}
    assert out.facts is not None and FactBase.model_validate_json(out.facts.resolve(tmp_path).read_text())


def test_a_gate_that_locks_on_a_degraded_check_is_a_fallback_not_a_pass(tmp_path, monkeypatch):
    """Was: when claim extraction failed the gate checked only sentences with a figure or a quote, still LOCKED,
    and the note never left factcheck.md."""
    import studio.factcheck.__main__ as FM

    class Rep:
        locked, counts, blockers, incomplete, status, edits = True, {}, [], [], "LOCKED", []
        notes = ["claim extraction failed (HTTP 500); claims come from code coverage only"]
    monkeypatch.setattr(FM, "run_gate", lambda out, *a, **k: Rep())
    monkeypatch.setattr(P, "_script_engine", lambda ctx: (None, None, None))
    out = P.FactGate().run(ctx_for(tmp_path, "factcheck", {"story": _story_files(tmp_path, "A fact.")}))
    assert out.locked and out.fallbacks and "degraded" in out.fallbacks[0]


def test_an_output_that_no_longer_validates_is_recorded_before_it_reruns(tmp_path):
    f = tmp_path / "facts.md"
    f.write_text("v1")
    ov = {"stages": {"reads": {"facts": str(f)}}}
    st = RunStore.create("t", root=tmp_path / "runs", overrides=ov)
    Orchestrator(DAG([ReadsFile()]), st, ov, say=lambda *_: None).run()
    rec = st.record("reads")
    st.save("reads", rec["key"], {"text": 5}, seconds=0, attempt=1)  # not a FileOut any more
    Orchestrator(DAG([ReadsFile()]), RunStore.open(st.dir), ov, say=lambda *_: None).run()
    assert [e for e in st.events() if e["event"] == "output_unreadable"]


def test_a_budget_that_cannot_fund_a_script_stops_before_anything_is_paid(tmp_path, v4):
    """The run's default budget ($6, orchestrator.DEFAULT_TOTAL_BUDGET) is below a lean v4 script's floor; the
    engine used to find out at the draft, after paying for material, judges, design and moments."""
    from studio.script_engine.runtime import StageLedger
    ang = AngleOut(topic="forever", brief="b", title="T")
    led = StageLedger(tmp_path / "costs.jsonl", {}, 3.0)
    out = SV.run_story(ctx_for(tmp_path, "story", {"angle": ang}, dict(v4["story"]), ledger=led), ang)
    assert out.status == "BUDGET_EXHAUSTED" and "needs at least" in out.reasons[0] and led.spent() == 0


# ---------------------------------------------------------------- open findings in other owners' files (proofs)

def test_open_planner_reads_the_story_engines_facts():
    from studio.planner.inputs import parse_facts
    assert parse_facts((EP02 / "facts.md").read_text())[0]


def test_open_story_engine_gates_new_text_in_a_new_directory(tmp_path):
    T = _story_tests()
    from studio.story.schemas import Architecture
    fs = __import__("studio.story.facts", fromlist=["load"]).load(EP02 / "facts.md")
    eng, _, _ = T._engine(tmp_path, fs)
    arch = Architecture.model_validate(T.arch_dict())
    dirs = []
    eng.gate_fn = lambda out, sp, dp, e: dirs.append(out) or {"status": "LOCKED", "blockers": [], "edits": []}
    for text in ("Rothstein paid once.", "Rothstein paid twice."):
        eng.stage_factgate(T.script([("OPEN", [T.sent(text)])], arch))
    assert dirs[0] != dirs[1]
