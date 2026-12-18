"""The quality regression harness (studio/evals): the comparison rules, baselines and history, a worse input failing
its suite, the committed tier-0 baselines holding on the current code, and tier 1 with stubbed judges ($0)."""
from __future__ import annotations

import json

import pytest
from pydantic import BaseModel

from studio.evals import core as C

pytestmark = pytest.mark.evals


def _failed(cases, suite: str) -> list[str]:
    rows = C.compare(cases, C.load_baseline(suite))
    return [f"{r.case}.{r.metric}" for r in rows if r.failed]


# ------------------------------------------------------------------------------------ the rules

def test_judge_directions_and_tolerance():
    assert C.judge(3, 2, "lower", 0) == "regressed"
    assert C.judge(3, 2, "lower", 1) == "ok"
    assert C.judge(1, 2, "lower", 0) == "improved"
    assert C.judge(0.40, 0.42, "higher", 0.01) == "regressed"
    assert C.judge(0.415, 0.42, "higher", 0.01) == "ok"
    assert C.judge(0.5, 0.42, "higher", 0.01) == "improved"
    assert C.judge(110, 100, "equal", 8) == "regressed"
    assert C.judge(92, 100, "equal", 8) == "ok"


def test_compare_new_missing_and_skipped_cases():
    base = {"cases": {"a": {"x": {"value": 1, "better": "lower", "tol": 0}, "gone": {"value": 0}},
                      "b": {"y": {"value": 5}}}}
    rows = C.compare([C.Case("a", [C.Metric("x", 1), C.Metric("fresh", 2)])], base)
    st = {(r.case, r.metric): r.status for r in rows}
    assert st[("a", "x")] == "ok" and st[("a", "fresh")] == "new" and st[("a", "gone")] == "missing"
    assert ("b", "y") not in st  # a case not run (e.g. --case) is not reported missing
    assert any(r.failed for r in rows)


def test_update_baseline_prints_diff_and_history_round_trips(tmp_path, capsys):
    from studio.evals.__main__ import main
    bl, hist = tmp_path / "bl", tmp_path / "h.jsonl"
    args = ["--suite", "diagram", "--case", "money_pipe_subset", "--baselines", str(bl), "--history", str(hist)]
    assert main(args + ["--update-baseline"]) == 0
    out = capsys.readouterr().out
    assert "+ money_pipe_subset.hard_issues = 0" in out
    doc = json.loads((bl / "diagram.json").read_text())
    doc["cases"]["money_pipe_subset"]["fill_min"]["value"] = 0.99   # pretend the baseline was much better
    (bl / "diagram.json").write_text(json.dumps(doc))
    assert main(args) == 1                                          # now the same code is a regression
    assert "regressed money_pipe_subset.fill_min" in capsys.readouterr().out
    assert main(args + ["--update-baseline"]) == 0
    assert "~ money_pipe_subset.fill_min: 0.99 ->" in capsys.readouterr().out
    runs = C.read_history(hist, "diagram")
    assert len(runs) == 3 and [r["passed"] for r in runs] == [True, False, True]
    assert main(["report", "--suite", "diagram", "--last", "3", "--history", str(hist), "--baselines", str(bl)]) == 0
    assert "money_pipe_subset.fill_min" in capsys.readouterr().out


# ------------------------------------------------------------------------------------ worse fails

def test_a_deliberately_worse_plan_fails_the_plan_suite():
    """Every graphic beat of the frozen slice becomes the same held money-pipe card: the lint must catch it."""
    from studio.evals.plan import case_slice_lint, load_slice
    plan, side = load_slice()
    assert not _failed([case_slice_lint(plan, side)], "plan")
    pipe = next(b for b in plan["beats"] if (b.get("graphic") or {}).get("component") == "money_pipe")
    worse = json.loads(json.dumps(plan))
    for b in worse["beats"]:
        keep = {k: b[k] for k in ("id", "start_frame", "duration_frames")}
        b.clear()
        b.update(json.loads(json.dumps(pipe)), **keep)
        b["camera"] = dict(b.get("camera") or {}, move="static", start_scale=1.0, end_scale=1.0)
        b["transition_in"] = "hard_cut"
    bad = _failed([case_slice_lint(worse, {})], "plan")
    assert "slice_v91_lint.lint_blocking" in bad, bad


def test_a_worse_planner_fails_the_plan_suite(monkeypatch):
    """A planner change that drops every camera move and repeats one shot type: the planner case fails."""
    from studio.evals import plan as P
    inp = P.load_planner_inputs()
    sp, _, _ = P.run_planner(inp, beam=4)
    worse = sp.model_copy(deep=True)
    first = next(s for s in worse.shots if s.move == "photo_print")
    keep = ("move", "component", "props", "kind", "media", "family", "asset", "camera", "transition", "credit")
    for s in worse.shots[:-1]:   # the same still, held, for the whole film
        for k in keep:
            setattr(s, k, json.loads(json.dumps(getattr(first, k))))
    bad = _failed([P.case_planner(worse, inp)], "plan")
    assert {"planner_ep01.distinct_moves", "planner_ep01.top_move_share"} <= set(bad), bad


def test_emptier_pixels_fail_the_pixel_case():
    import numpy as np
    from studio.editorial.pixel_qc import Samples
    from studio.evals.plan import case_slice_pixels, load_samples
    smp = load_samples()
    fr = smp.frames.copy()
    fr[:, 30:70, :, :] = np.array([14, 21, 32], np.uint8)   # wipe the middle band to the stage ground
    bad = _failed([case_slice_pixels(samples=Samples(fr, smp.fps))], "plan")
    assert "slice_v91_pixels.occupancy_median" in bad, bad


def test_a_smaller_diagram_fails_the_diagram_suite(tmp_path):
    from studio.evals.diagram import DIR, case_hand
    raw = json.loads((DIR / "forever_scale.diagram.json").read_text())
    for e in raw["elements"]:
        if e.get("kind") == "token" and e.get("text"):
            e["size"] = 0.6 * float(e.get("size", 1))
    p = tmp_path / "small.json"
    p.write_text(json.dumps(raw))
    bad = _failed([case_hand(p)], "diagram")
    assert "forever_scale_hand.hard_issues" in bad, bad


def test_a_worse_ranker_fails_the_sourcing_suite(monkeypatch):
    from studio.evals.sourcing import case_acceptance
    from studio.sourcing import real_library as RL
    monkeypatch.setattr(RL, "score", lambda c, need: -RL.relevance(c, need))   # prefer the least relevant
    bad = _failed([case_acceptance()], "sourcing")
    assert "ep02_acceptance.files_matched" in bad, bad


# ------------------------------------------------------------------------------------ tier 0 holds

def test_tier0_matches_the_committed_baselines():
    """The CI gate in miniature: every tier-0 suite on the current code against fixtures/evals/baselines."""
    from studio.evals import SUITES
    from studio.evals.__main__ import run_suite

    class A:
        case = candidate = plan = shotplan = video = spec = story = recording = None
    bad = []
    for s in SUITES:
        bad += _failed(run_suite(s, A), s)
    assert not bad, f"regressed against the baseline: {bad} (python -m studio.evals -v for details)"


# ------------------------------------------------------------------------------------ tier 1, stubbed

class Pick(BaseModel):
    winner: str


class StubInner:
    def __init__(self, usd=0.01):
        self.n, self.usd, self._spent = 0, usd, 0.0

    def spent(self):
        return self._spent

    def call(self, *, agent, model, schema, prompt, system="", prefix="", **kw):
        self.n += 1
        self._spent += self.usd
        return schema(winner="A")


def test_replay_judge_records_replays_and_keeps_the_budget(tmp_path):
    from studio.evals.tier1 import EvalBudgetExceeded, ReplayJudge, ReplayMiss
    costs = tmp_path / "costs.jsonl"
    inner = StubInner(0.01)
    j = ReplayJudge(inner, max_usd=0.05, est_usd=0.02, cache_root=tmp_path / "c", cost_log=costs)
    assert j.call(agent="t.1", model="fam/m", schema=Pick, prompt="p1").winner == "A"
    assert inner.n == 1 and j.spent == pytest.approx(0.01)
    j2 = ReplayJudge(None, max_usd=0, cache_root=tmp_path / "c", cost_log=costs)   # replay only, $0
    assert j2.call(agent="t.1", model="fam/m", schema=Pick, prompt="p1").winner == "A" and j2.replayed == 1
    with pytest.raises(ReplayMiss):
        j2.call(agent="t.2", model="fam/m", schema=Pick, prompt="changed prompt")
    j.call(agent="t.3", model="fam/m", schema=Pick, prompt="p3")
    j.call(agent="t.4", model="fam/m", schema=Pick, prompt="p4")
    j.call(agent="t.5", model="fam/m", schema=Pick, prompt="p5")    # 0.03 spent + 0.02 estimate fits 0.05
    with pytest.raises(EvalBudgetExceeded):                          # 0.04 + 0.02 does not
        j.call(agent="t.6", model="fam/m", schema=Pick, prompt="p6")
    assert j.spent <= 0.05 + 1e-9
    log = [json.loads(x) for x in costs.read_text().splitlines()]
    assert any(r["replayed"] for r in log) and sum(r["usd"] for r in log) <= 0.05 + 1e-9
    assert all("/" not in r["model_family"] for r in log)


def test_script_gate_with_stubbed_judges_then_replayed(tmp_path):
    """The final gate (>= 6 of 8 against the champion) through ReplayJudge: a stub that always prefers the
    candidate passes it; the second run replays every verdict and pays nothing."""
    from studio.evals.tier1 import ReplayJudge, case_script_gate

    class Judge:
        n = 0

        def call(self, *, agent, model, schema, prompt, system="", **kw):
            Judge.n += 1
            first_is_candidate = prompt.index("NEW SCRIPT MARKER") < prompt.index("=== B ===")
            w = "A" if first_is_candidate else "B"
            return schema.model_validate({"overall": w, "hook": w, "held": w, "character": w, "ending": w,
                                          "first_exit_a": "", "first_exit_b": "", "why": "stub"})
    text = "NEW SCRIPT MARKER. " + "A short candidate script. " * 20
    judges, weights = ["fam1/j1", "fam2/j2"], {"fam1/j1": 1.0, "fam2/j2": 1.0}
    j = ReplayJudge(Judge(), max_usd=1.0, est_usd=0.02, cache_root=tmp_path / "c", cost_log=tmp_path / "k.jsonl")
    c = case_script_gate(j, text, judges=judges, weights=weights)
    v = c.values()
    assert v["gate_pass"] == 1 and v["wins"] == 8 and Judge.n == 8
    r = ReplayJudge(None, max_usd=0, cache_root=tmp_path / "c", cost_log=tmp_path / "k.jsonl")
    assert case_script_gate(r, text, judges=judges, weights=weights).values()["wins"] == 8
    assert Judge.n == 8 and r.replayed == 8 and r.spent == 0


def test_tier1_cli_needs_max_usd_and_never_pays_without_live(tmp_path, monkeypatch, capsys):
    from studio.evals.__main__ import main
    monkeypatch.setenv("STUDIO_CACHE_DIR", str(tmp_path))
    from studio import cache as K
    K.reset_registry()
    cand = tmp_path / "c.txt"
    cand.write_text("A new script. " * 30)
    with pytest.raises(SystemExit):
        main(["--tier", "1", "--candidate", str(cand), "--no-history"])
    rc = main(["--tier", "1", "--max-usd", "0", "--candidate", str(cand), "--no-history",
               "--baselines", str(tmp_path / "bl")])
    out = capsys.readouterr().out
    assert "no recorded verdict" in out and "0 paid" in out
    assert rc == 3   # not judged: neither a pass nor a regression
    K.reset_registry()
