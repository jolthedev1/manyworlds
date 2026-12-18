"""The offline golden run: `studio run` from a topic to the publish folder on recorded provider answers.

Every stage is the real one (studio/run/pipeline.py: target_dag) except where a provider would be called:

    angle      the stage's own brief override (no model)
    story      script engine, replayed from fixtures/e2e/cassette (STUDIO_PIPELINE_LLM=replay:...)
    factcheck  the fact gate, same cassette; every page fetch meets the network guard (offline)
    tts        espeak (the local test voice): no paid narration
    sourcing   the real-image library over the recorded Commons/LoC API (STUDIO_SOURCING_HTTP=replay)
    diagram    the real stage on a given DiagramSpec (fixtures/e2e/diagram.json): the planner builds the spine
               diagram from it (states, an emphasis-only state that adds nothing, the spec in every shot's props)
    shots/plan the shot planner and the plan stage; CLIP is offline (tags only), the score is off (fast) or
               scored from a synth music library (slow)
    render     fast: the real segment cache, concat and mux, with a stub runner that writes test-pattern
               segments instead of starting Remotion; slow (`-m e2e`): the real Remotion render at 1/4 size
    qc         the real cut QC (pixel layout checks are ignored on the stub's test pattern)
    package    real

The network is off for the whole run (every socket connect and DNS lookup raises), paid keys are removed from
the environment, and the run's cost ledger must read $0. Rebuild the recorded answers with
`PYTHONPATH=. python fixtures/e2e/make_fixture.py`.

What it catches: any stage whose output stops validating against its contract (studio/run/contracts.py), an
artifact a stage points at that is missing or changed, a file one stage hands the next that no longer parses
as its schema (words.json, ShotPlan, RenderPlan, the rights ledger), a stage that starts asking a provider for
something the recording lacks, a picture or music take on screen with no rights-ledger entry, and a run that
does not end LOCKED.
"""
from __future__ import annotations

import functools
import json
import os
import re
import shutil
import socket
import subprocess
import wave
from pathlib import Path

import pytest

from fixtures.e2e import make_fixture as F
from studio.run.contracts import LOCKED, NEEDS_REPAIR, SendBack, ShotPlan
from studio.run.orchestrator import Orchestrator
from studio.run.pipeline import target_dag
from studio.run.store import RunStore

ROOT = Path(__file__).resolve().parents[1]
FX = ROOT / "fixtures" / "e2e"
# Measured from the frames; meaningless on the stub's test pattern (the real-render variant runs them).
PIXEL_CHECKS = ["empty_graphic", "graphic_fill", "legibility", "skinny_bars", "blank_entry", "motion_artifacts",
                "black_open"]
PAID_ENV = re.compile(r"(API_KEY|_TOKEN|_SECRET|^FAL_KEY|^HF_TOKEN)$")

needs_tools = pytest.mark.skipif(not (shutil.which("ffmpeg") and shutil.which("ffprobe") and
                                      (shutil.which("espeak-ng") or shutil.which("espeak"))),
                                 reason="the e2e run needs ffmpeg, ffprobe and espeak-ng")


def overrides(**stages) -> dict:
    ov = {"budget": {"total": 1.0},
          "stages": {"angle": {"brief": F.BRIEF, "title": "The Coin That Loses Money"},
                     "story": {"engine": "script_engine", "models": F.ROLES},
                     "factcheck": {"models": F.ROLES},
                     "sourcing": {"needs": str(FX / "needs.yaml")},
                     "diagram": {"spec": str(FX / "diagram.json")},
                     "shots": {"labels": False},   # the model labels are on by default; offline here
                     "plan": {"score": False},
                     "qc": {"ignore": PIXEL_CHECKS}}}
    for name, cfg in stages.items():
        ov["stages"][name] = cfg
    return ov


def stub_runner(job_file: Path) -> None:
    """Stands in for renderer/render_segments.mjs: one test-pattern segment per job entry, exact frame counts."""
    job = json.loads(Path(job_file).read_text())
    fps = json.loads(Path(job["plan"]).read_text())["fps"]
    for s in job["segments"]:
        a, b = s["frames"]
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", f"testsrc2=s=480x270:r={fps}",
                        "-frames:v", str(b - a + 1), "-c:v", "libx264", "-preset", "ultrafast", "-pix_fmt", "yuv420p",
                        s["out"]], check=True)


@pytest.fixture
def offline(tmp_path, monkeypatch):
    """No network, no paid keys, providers replayed from fixtures/e2e, caches and runs under tmp_path."""
    for k in list(os.environ):
        if PAID_ENV.search(k):
            monkeypatch.delenv(k)
    for k, v in {"STUDIO_PIPELINE_LLM": f"replay:{FX / 'cassette'}", "STUDIO_PIPELINE_SEARCH": f"replay:{FX / 'cassette'}",
                 "STUDIO_TTS": "espeak", "STUDIO_ALIGNER": "provider", "STUDIO_SOURCING_HTTP": "replay",
                 "STUDIO_SOURCING_CASSETTES": str(FX / "http"), "STUDIO_SOURCING_VISION_USD": "0",
                 "STUDIO_CACHE_DIR": str(tmp_path / "cache"), "STUDIO_RUNS_DIR": str(tmp_path / "runs")}.items():
        monkeypatch.setenv(k, v)

    def refuse(*a, **k):
        raise F.NetworkDisabled("network disabled (offline e2e)")
    for obj, name in ((socket.socket, "connect"), (socket.socket, "connect_ex"), (socket, "create_connection"),
                      (socket, "getaddrinfo")):
        monkeypatch.setattr(obj, name, refuse)

    from studio.planner import embed

    def no_clip():
        raise RuntimeError("offline: no CLIP weights")  # as on a fresh CI box; tags decide picture relevance
    monkeypatch.setattr(embed, "_clip", no_clip)
    return tmp_path


def stub_render(monkeypatch):
    from studio.run import segments
    monkeypatch.setattr(segments, "render_segmented", functools.partial(segments.render_segmented, runner=stub_runner))


def run(tmp_path, ov) -> tuple:
    store = RunStore.create(F.TOPIC, root=tmp_path / "runs", overrides=ov)
    res = Orchestrator(target_dag(), store, ov, say=lambda *_: None).run()
    return res, store


# ---------------------------------------------------------------- what a finished run must hold

def ffprobe(path: Path) -> dict:
    out = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration:stream=codec_type",
                          "-of", "json", str(path)], capture_output=True, text=True, check=True).stdout
    return json.loads(out)


def assert_contracts(store: RunStore, dag) -> dict:
    """Every stage's saved output validates against its contract, its artifacts are intact, and the files handed
    downstream parse as the schema the next stage reads. Returns the outputs by stage."""
    from studio.schemas.render_plan import RenderPlan
    from studio.schemas.voice import WordAlignment
    from studio.script_engine.author import FactBase

    outs = {}
    for name in dag.order:
        rec = store.record(name)
        assert rec is not None, f"{name} has no saved output"
        out = dag.stages[name].output.model_validate(rec["output"])
        assert out.status == "READY", (name, out.status, out.reasons)
        bad = [a.path for a in out.artifacts() if not a.intact(store.dir)]
        assert not bad, f"{name}: artifacts missing or changed: {bad}"
        outs[name] = out
    p = lambda a: a.resolve(store.dir)  # noqa: E731

    story = outs["story"]
    assert story.engine == "script_engine" and story.words > 40 and story.display is not None
    FactBase.model_validate_json(p(story.facts).read_text())
    assert outs["factcheck"].locked
    words = WordAlignment.model_validate_json(p(outs["tts"].words).read_text())
    assert words.words and 18 < words.duration < 40, words.duration
    with wave.open(str(p(outs["tts"].vo))) as w:
        assert abs(w.getnframes() / w.getframerate() - words.duration) < 1.0
    src = outs["sourcing"]
    assert src.picks >= 4 and src.gaps == 0, (src.picks, src.gaps, src.notes)
    sp = ShotPlan.model_validate_json(p(outs["shots"].plan).read_text())
    assert len(sp.shots) == outs["shots"].shots >= 3
    assert all(s.reason for s in sp.shots), "every planned shot says why"
    plan = outs["plan"]
    rp = RenderPlan.model_validate_json(p(plan.render_plan).read_text())
    assert words.duration <= rp.duration_frames / rp.fps <= words.duration + 8.0  # the narration, then the end card
    probe = ffprobe(p(outs["render"].video))
    assert {s["codec_type"] for s in probe["streams"]} == {"video", "audio"}
    assert abs(float(probe["format"]["duration"]) - rp.duration_frames / rp.fps) < 0.5
    [SendBack.model_validate(i) for i in json.loads(p(outs["qc"].report).read_text())]
    pkg = {Path(a.path).name for a in outs["package"].files}
    rid = store.dir.name
    assert {f"{rid}.mp4", f"{rid}.srt", "credits.txt", "description.md", "qc_report.json"} <= pkg, pkg
    return outs


def plan_media(store: RunStore, plan_out) -> set[str]:
    """Files under the plan's public dir that the render plan puts on screen or on the soundtrack (fonts aside)."""
    public = Path(plan_out.public_dir)
    text = plan_out.render_plan.resolve(store.dir).read_text()
    refs = set(re.findall(r'"((?:[\w.-]+/)*[\w.-]+\.(?:jpe?g|png|webp|gif|mp4|mov|webm|wav|mp3|m4a))"', text))
    return {r for r in refs if (public / r).is_file() and not r.startswith(("fonts/", "geo/"))}


def assert_rights(store: RunStore, outs: dict, *, narration: str) -> None:
    """Every asset the cut uses has a rights-ledger entry: pictures in the sourcing ledger, music takes in the
    score's ledger. The narration is the run's own TTS (`narration` names its file)."""
    from studio.schemas.ledger import LedgerEntry
    src = outs["sourcing"]
    ledger = [LedgerEntry.model_validate(e) for e in json.loads(src.ledger.resolve(store.dir).read_text())]
    assert ledger and all(e.license_status == "confirmed" and e.source_url and e.attribution_text for e in ledger)
    pictures = {Path(e.asset_uri).name for e in ledger}
    music: set[str] = set()
    db = outs["plan"].render_plan.resolve(store.dir).parent / "score" / "ledger.db"
    if db.exists():
        from studio.db import connect
        from studio.ledger import RightsLedger
        led = RightsLedger(connect(db))
        music = {Path(e.asset_uri).name for e in led.for_video(json.loads(
            outs["plan"].render_plan.resolve(store.dir).read_text())["video_id"])}
    used = plan_media(store, outs["plan"])
    assert used, "the plan puts no media on screen"
    unlicensed = []
    for r in sorted(used):
        name = Path(r).name
        if name == narration or (r.endswith(".wav") and name == "mix.wav" and music):
            continue
        if name not in pictures | music:
            unlicensed.append(r)
    assert not unlicensed, f"on screen without a rights-ledger entry: {unlicensed}"
    credits = (Path(store.dir) / outs["package"].dir / "credits.txt").read_text()
    for e in ledger:
        if e.asset_uri in {Path(r).name for r in used}:
            assert e.creator and e.creator in credits, f"{e.asset_uri}: {e.creator} missing from the credits"


def assert_no_spend(store: RunStore) -> None:
    costs = store.dir / "costs.jsonl"
    rows = [json.loads(x) for x in costs.read_text().splitlines() if x.strip()] if costs.exists() else []
    assert sum(float(r.get("usd", 0)) for r in rows) == 0, rows
    assert json.loads((store.dir / "status.json").read_text())["spend"]["total"]["spent"] == 0


# ---------------------------------------------------------------- the runs

@needs_tools
def test_golden_run_topic_to_package_offline(offline, monkeypatch):
    stub_render(monkeypatch)
    res, store = run(offline, overrides())
    assert res.status == LOCKED and res.exit_code == 0, res.reasons
    assert json.loads((store.dir / "status.json").read_text())["status"] == LOCKED
    outs = assert_contracts(store, target_dag())
    assert {r["stage"]: r["state"] for r in res.table} == {n: "ran" for n in target_dag().order}
    st = json.loads((store.dir / "status.json").read_text())
    assert st["fact_gate"]["state"] == "LOCKED" and not res.reasons
    assert "UNCHECKED.txt" not in {Path(a.path).name for a in outs["package"].files}
    sp = ShotPlan.model_validate_json(outs["shots"].plan.resolve(store.dir).read_text())
    spine = [s for s in sp.shots if s.component == "spine_diagram"]
    assert spine and all(s.props.get("spec", {}).get("id") == "penny_loss" for s in spine), \
        [(s.id, s.move) for s in sp.shots]
    assert_rights(store, outs, narration=Path(outs["tts"].vo.path).name)
    assert_no_spend(store)
    assert store.sendbacks()["iterations"] == 0
    # resume: nothing reruns, nothing is spent
    res2 = Orchestrator(target_dag(), RunStore.open(store.dir), overrides(), say=lambda *_: None).run()
    assert res2.status == LOCKED and {r["state"] for r in res2.table} <= {"cached", "provided"}


@needs_tools
def test_a_qc_finding_is_sent_back_to_its_owner_and_the_round_runs(offline, monkeypatch):
    """QC flags a shot once; the orchestrator routes it to `shots` (CHECK_OWNER), reruns shots with the issue in
    ctx.issues and everything downstream that changed, then checks again."""
    from studio.editorial import cut_qc
    from studio.planner import stage as planner_stage
    stub_render(monkeypatch)
    real_check, real_shots = cut_qc.check_cut, planner_stage.run_shots
    qc_calls, shots_seen = [], []

    def check_cut(*a, **k):
        found = real_check(*a, **k)
        qc_calls.append(len(found))
        if len(qc_calls) == 1:
            found.append(cut_qc.Finding("too_short", 9.0, "u003 (photo_prop) holds 1.1 s; a print needs 2.0 s",
                                        "hold the print longer or merge it with its neighbour", "major", "u003"))
        return found

    def run_shots(ctx):
        shots_seen.append([i.check for i in ctx.issues])
        return real_shots(ctx)
    monkeypatch.setattr(cut_qc, "check_cut", check_cut)
    monkeypatch.setattr(planner_stage, "run_shots", run_shots)

    res, store = run(offline, overrides())
    sb = store.sendbacks()
    assert sb["iterations"] == 1 and [i["check"] for i in sb["stages"]["shots"]] == ["too_short"]
    assert sb["log"][0]["from"] == "qc"
    assert any(e["event"] == "send_back" and e["to"] == ["shots"] for e in store.events())
    assert shots_seen == [[], ["too_short"]], shots_seen  # the owner reran with the issue attached
    starts = [e for e in store.events() if e["event"] == "start" and e["stage"] == "shots"]
    assert [e["attempt"] for e in starts] == [1, 2] and starts[1]["issues"] == 1
    # The planner turns the finding into a repair constraint (u003 may not keep its move), plans u003 again,
    # everything downstream reruns, and QC (which flagged it once) passes: the run locks after one round.
    assert res.status == LOCKED, res.reasons
    assert "u003:" in (store.dir / "stages" / "shots" / "work" / "repair_diff.md").read_text()
    assert_no_spend(store)


@needs_tools
def test_a_finding_the_planner_cannot_clear_survives_and_stops_the_run(offline, monkeypatch):
    """QC flags u003 whatever the plan puts there: the planner repairs once, the finding comes back unchanged, and
    the run stops NEEDS_REPAIR (another round would be a no-op) instead of looping."""
    from studio.editorial import cut_qc
    stub_render(monkeypatch)
    real_check = cut_qc.check_cut

    def check_cut(*a, **k):
        return real_check(*a, **k) + [cut_qc.Finding("too_short", 9.0, "u003 reads too briefly", "hold it longer",
                                                     "major", "u003")]
    monkeypatch.setattr(cut_qc, "check_cut", check_cut)
    res, store = run(offline, overrides())
    assert res.status == NEEDS_REPAIR and "survived their send-back" in res.reasons[0], res.reasons
    assert store.sendbacks()["iterations"] == 1


@needs_tools
def test_a_qc_send_back_to_the_shot_planner_repairs_the_cut(offline, monkeypatch):
    from studio.editorial import cut_qc
    stub_render(monkeypatch)
    real_check = cut_qc.check_cut
    plans: list[str] = []

    def check_cut(plan_json, *a, **k):  # flags u003 for as long as the plan keeps it unchanged
        found = real_check(plan_json, *a, **k)
        beats = {b["id"]: b for b in json.loads(Path(plan_json).read_text())["beats"]}
        sig = json.dumps(beats.get("u003"), sort_keys=True)
        plans.append(sig)
        if sig == plans[0]:
            found.append(cut_qc.Finding("too_short", 9.0, "u003 reads too briefly", "hold it longer", "major", "u003"))
        return found
    monkeypatch.setattr(cut_qc, "check_cut", check_cut)
    res, store = run(offline, overrides())
    assert res.status == LOCKED, res.reasons
    assert len(plans) == 2 and plans[1] != plans[0]  # the second attempt is a different plan for u003
    sp = ShotPlan.model_validate_json((store.dir / "stages" / "shots" / "work" / "shotplan.json").read_text())
    u3 = next(s for s in sp.shots if s.id == "u003")
    assert "repairs QC too_short" in u3.reason
    rep = sp.stats["repairs"]
    assert rep[0]["unit"] == "u003" and rep[0]["ban_moves"] and u3.move not in rep[0]["ban_moves"]


@needs_tools
def test_golden_run_without_a_diagram(offline, monkeypatch):
    """No spine diagram for this episode (the diagram stage provided empty): the planner plans without one."""
    stub_render(monkeypatch)
    res, store = run(offline, overrides(diagram={"provide": {}}))
    assert res.status == LOCKED, res.reasons
    sp = ShotPlan.model_validate_json(
        (store.dir / store.record("shots")["output"]["plan"]["path"]).read_text())
    assert not [s for s in sp.shots if s.component == "spine_diagram"]


def test_a_default_run_includes_the_fact_gate():
    dag = target_dag()
    assert "factcheck" in dag.required(["package"], set())
    assert "factcheck" in dag.required(["tts"], set())
    assert "factcheck" in dag.required(["package"], {"story"})  # a person's script is still fact-checked


@needs_tools
def test_a_dev_run_may_skip_the_fact_gate_and_is_marked_unchecked(offline, monkeypatch):
    """The only way past the gate is the explicit dev override with a reason; the status and the package say so."""
    stub_render(monkeypatch)
    res, store = run(offline, overrides(factcheck={"skip": "layout test, not for publishing"}))
    assert res.status == LOCKED and res.reasons[0].startswith("UNCHECKED: the fact gate was skipped"), res.reasons
    st = json.loads((store.dir / "status.json").read_text())
    assert st["fact_gate"] == {"state": "SKIPPED", "detail": "was skipped by a dev override (layout test, not for "
                                                             "publishing)"}
    assert "Fact gate: **SKIPPED**" in (store.dir / "STATUS.md").read_text()
    pkg = store.dir / "package"
    assert "NOT FOR PUBLISHING" in (pkg / "UNCHECKED.txt").read_text()
    assert (pkg / "description.md").read_text().startswith("> UNCHECKED, NOT FOR PUBLISHING")
    # a skip with no reason is refused
    res2, _ = run(offline / "b", overrides(factcheck={"skip": " "}))
    assert res2.status == "BLOCKED" and "needs a reason" in res2.reasons[0], res2.reasons


@needs_tools
@pytest.mark.render
@pytest.mark.e2e
def test_golden_run_real_render_and_score(offline, monkeypatch):
    """The slow variant (scheduled CI job): the real Remotion segment render at 1/4 size and the score from a
    synth music library (no generation, no spend); QC runs every check on the real frames except the three
    measured in 1080p pixels."""
    if not (ROOT / "renderer" / "node_modules").is_dir() or not shutil.which("node"):
        pytest.skip("renderer dependencies not installed (cd renderer && npm ci)")
    from studio.planner import scoring
    from studio.run import segments
    from studio.score.generate import Brief, SynthGenerator

    lib = offline / "music_library"
    for mood in ("tense", "curious", "drive", "resolve"):
        SynthGenerator().generate(Brief(caption=f"{mood} bed", mood=mood, seconds=30.0), offline / "takes" / mood,
                                  seeds=[0], cache=lib)
    monkeypatch.setattr(scoring, "LibraryGenerator", functools.partial(scoring.LibraryGenerator, lib))
    monkeypatch.setattr(segments, "render_segmented",
                        functools.partial(segments.render_segmented, scale=0.25, concurrency=2))
    # px thresholds are tuned at 1080p; at 1/4 size they misfire, so only those three are left out here
    res, store = run(offline, overrides(plan={"score": True}, qc={"ignore": ["graphic_fill", "legibility", "skinny_bars"]}))
    outs = {n: target_dag().stages[n].output.model_validate(store.record(n)["output"])
            for n in target_dag().order if store.record(n)}
    assert "render" in outs and outs["render"].rendered >= 1, res.reasons
    assert res.status == LOCKED, res.reasons
    outs = assert_contracts(store, target_dag())
    assert outs["plan"].audio is not None and outs["plan"].audio.path.endswith("mix.wav"), "the score did not run"
    assert_rights(store, outs, narration=Path(outs["tts"].vo.path).name)
    assert_no_spend(store)
