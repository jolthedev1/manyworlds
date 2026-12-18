"""The packaging promise drives the script end to end (no network, no spend): the run's angle stage researches,
packages and decides (studio.run.promise), the HookContract rides on AngleOut to the story stage, and the Story
Engine's miner, architect, hook and cold-open writers, checks and harm check are held to it."""

from __future__ import annotations

import json

import pytest

from studio.ideation.contract import image_problems, image_terms
from studio.run import promise as PR
from studio.run.contracts import BLOCKED, READY, AngleOut
from studio.run.stage import StageContext
from studio.schemas.creative import HookContract
from studio.script_engine.runtime import StageLedger
from studio.story import architect as A
from studio.story import checks as C
from studio.story import facts as F
from studio.story import harm as H
from studio.story.schemas import Architecture

from tests import test_story_engine as T


@pytest.fixture
def arch() -> Architecture:
    return Architecture.model_validate(T.arch_dict())


@pytest.fixture(scope="module")
def ep02_facts() -> F.FactSheet:
    return F.load(T.EP02 / "facts.md", T.EP02 / "facts_verified.md", T.EP02 / "script_fixes.md")

# ---------------------------------------------------------------- the salad-oil case, in miniature

SALAD = [
    ("F05", "PRESS", "Allied Crude Vegetable Oil stored its salad oil in tanks at a tank farm in Bayonne, New Jersey."),
    ("F17", "SECONDARY", "Later secondary summaries describe the tank-farm deception as using water-filled tanks, "
                         "hidden compartments, and oil moved from tank to tank so it could be counted twice."),
    ("F26", "PRIMARY", "When the fraud was discovered, the relatively small quantity of oil that remained in the "
                       "warehouse tanks sold for six million dollars."),
    ("F33", "PRESS", "The scheme relied on warehouse receipts that purported to show oil stored in the Bayonne tanks."),
    ("F44", "PRESS", "The New York Stock Exchange suspended Ira Haupt and Co. in November 1963."),
]


def salad_sheet(**status) -> F.FactSheet:
    fs = F.FactSheet()
    for fid, st, text in SALAD:
        fs.facts[fid] = F.Fact(id=fid, text=text, status=status.get(fid, st))
    return fs


def salad_contract(**over) -> HookContract:
    d = dict(title="The Oil Tanks That Held Seawater", thumbnail_text="$100 million of water",
             thumbnail_image="A Bayonne oil tank, its hatch open, full of water", promise="Allied's tanks held water, "
             "and banks lent against receipts for oil that was never there.", promise_terms=["tanks", "water"],
             payoff_facts=[SALAD[1][2]], fact_ids=["F17"])
    d.update(over)
    return HookContract(**d)


def salad_design(q1_beats: list[str], promise: str = "the tanks, paid by 20 s", scene_where="New York Stock Exchange",
                 scene_action="The Exchange suspends Haupt") -> Architecture:
    d = T.arch_dict(promise=promise, promise_terms=["paid"])
    d["sequences"][0].update(title="The Notice", beats=q1_beats, turn="the notice freezes strangers",
                             scenes=[{"when": "November 1963", "where": scene_where, "who": ["the Exchange"],
                                      "action": scene_action, "source": "F44"}])
    for sp in d["set_pieces"]:
        sp.update(where="a floor", object="a notice", visual="a notice")
    for q in d["sequences"][1:]:
        q["scenes"] = [{"when": "1963", "where": "an office", "who": ["Haupt"], "action": "calls", "source": "F44"}]
    return Architecture.model_validate(d)


def test_image_terms_are_the_pictures_words_the_research_has():
    c = salad_contract(thumbnail_image="A tiny Bayonne oil tank in the centre, water pouring from its open hatch")
    terms = image_terms(c, [t for _, _, t in SALAD])
    assert terms == ["bayonne", "oil", "tank", "water"]  # staging ('tiny', 'centre', 'pouring', 'hatch') is not
    assert image_problems(c, "The tanks at Bayonne held oil.", [t for _, _, t in SALAD]) == ["water"]
    assert image_problems(c, "Bayonne: oil tanks full of seawater.", [t for _, _, t in SALAD]) == []
    # a picture element only a banned fact has grounds nothing
    assert "water" not in image_terms(c, [SALAD[0][2]])
    # a compound the research splits is grounded by its part; staging words never are
    sea = salad_contract(thumbnail_image="A Bayonne oil tank, hatch open, seawater under a thin skin of oil")
    assert image_terms(sea, [t for _, _, t in SALAD]) == ["bayonne", "oil", "tank", "water"]


def test_the_design_must_show_the_thumbnail_picture_a_secondary_source_is_no_excuse():
    """The live salad-oil failure: the design opened on the Exchange's notice and dropped the water-filled tanks
    because F17 is a secondary source. Code now finds it, names the fact, and refuses 'secondary' as the reason."""
    c = salad_contract()
    fs = salad_sheet()
    nyse = salad_design(["The Exchange suspends Ira Haupt", "the notice is on screen"])
    probs = A.contract_problems(nyse, c, fs)
    assert any("'water'" in p and "F17 SECONDARY" in p for p in probs), probs
    assert any("leave out the package's words" in p for p in probs)
    merged = A.apply_contract(nyse, c)
    assert merged.promise_terms == ["paid", "tanks", "water"]
    assert not any("leave out" in p for p in A.contract_problems(merged, c, fs))
    # 'forbidden' on a secondary source is not accepted...
    excuse = salad_design(["The Exchange suspends Ira Haupt"],
                          promise="IMAGE FORBIDDEN: F17 is only a secondary summary")
    assert any("'water'" in p for p in A.contract_problems(excuse, c, fs))
    # ...a conflict in the record is, when the design names it
    assert not [p for p in A.contract_problems(A.apply_contract(excuse, c), c, salad_sheet(F17="CONFLICT"))
                if "'water'" in p]
    # a design that opens at the tanks keeps the contract
    tanks = A.apply_contract(salad_design(["An inspector climbs a Bayonne tank and finds water under the oil",
                                           "the receipts say oil"], scene_where="the Bayonne tank farm",
                                          scene_action="an inspector dips a tank"), c)
    assert A.contract_problems(tanks, c, fs) == []
    assert any("'water'" in p for p in A.problems(nyse, fs, words=T.WORDS, wpm=155, contract=c))


def test_the_design_prompt_carries_the_contract_and_is_unchanged_without_one():
    kw = dict(title="t", thumbnail="", promise="", brief="b", protagonist="p", words=(100, 400), wpm=155, series="",
              past="")
    plain = A.design_prompt("protagonist", **kw)
    assert "PACKAGING CONTRACT" not in plain and plain == A.design_prompt("protagonist", **kw, contract="")
    from studio.ideation.contract import brief_block
    withc = A.design_prompt("protagonist", **kw, contract=brief_block(salad_contract()))
    assert "PACKAGING CONTRACT" in withc and "secondary source" in withc and "IMAGE FORBIDDEN" in withc
    assert withc.replace(brief_block(salad_contract()) + "\n\n" + A.CONTRACT_RULES + "\n\n", "") == plain


def _plain_script(first: str):
    return T.script([("OPEN", [T.sent(x) for x in first.split(". ") if x])] +
                    [("BUT", [T.sent("Rothstein kept flying to London and back for lunch.")]) for _ in (2, 3)], None)


def test_check_promise_holds_the_first_seconds_to_the_contract(arch):
    c = salad_contract()
    cfg = C.CheckConfig(contract=c, contract_facts=[t for _, _, t in SALAD])
    bad = C.Report()
    C.check_promise(_plain_script("The Exchange suspended a broker in November. Strangers would pay"), arch, cfg, bad)
    hard = [p.msg for p in bad.problems if p.check == "promise" and p.hard]
    assert any("tanks, water" in m for m in hard), hard
    good = C.Report()
    C.check_promise(_plain_script("In Bayonne the tanks held water. A skin of oil floated on top. Forever"), arch,
                    cfg, good)
    assert not [p for p in good.problems if "packaging" in p.msg]


def test_harm_rejects_a_pass_that_breaks_the_contract_only():
    c = salad_contract()

    def probs(text):
        from studio.story.writing import contract_problems
        return contract_problems(text, c, [t for _, _, t in SALAD])
    kept = _plain_script("In Bayonne the tanks held water. A skin of oil floated on top")
    broke = _plain_script("A broker was suspended in November. Strangers would pay")
    assert not H.check(broke, kept, word_range=(1, 999), contract=probs).ok
    assert any(p.startswith("contract:") for p in H.check(broke, kept, word_range=(1, 999), contract=probs).problems)
    # a problem the previous pass already had is standing, not a regression
    assert H.check(broke, broke, word_range=(1, 999), contract=probs).ok
    assert H.check(kept, broke, word_range=(1, 999), contract=probs).ok


# ---------------------------------------------------------------- the engine, end to end, with a contract

FOREVER = dict(title="The Man Who Bought Forever", thumbnail_text="forever?",
               thumbnail_image="the seat beside him at the counter, booked for Bag",
               promise="A man paid once to fly forever, and the airline took it back.", promise_terms=["forever"])


def test_the_engine_writes_to_the_contract(tmp_path, ep02_facts):
    """The contract reaches the miner, the architect, the hook and cold-open writers and the author; a design that
    leaves out the thumbnail's picture is repaired; hooks that break the contract never enter the rounds; the final
    script is checked against it (contract_report.json)."""
    from studio.story.client import ScriptedLLM
    from studio.story.models import MODES
    from studio.story.pipeline import StoryEngine, StoryInputs
    base = T._fake_world()
    seat_hook = "The seat beside him at the counter was booked for a passenger called Bag. He had paid for forever."

    def world(agent, schema, text):
        r = base(agent, schema, text)
        if schema.__name__ == "Architecture" and ".fix" in agent:   # the repair puts the picture in Q1
            r = json.loads(json.dumps(r))
            r["sequences"][0]["beats"] = ["he books the seat beside him for Bag at the counter", "they audit"]
        if schema.__name__ == "Hooks":
            r = {"hooks": r["hooks"] + [{"lens": "seat", "text": seat_hook, "probability": 0.05}]}
        return r
    led = StageLedger(tmp_path / "out" / "costs.jsonl", dict(MODES["lean"].caps), MODES["lean"].total)
    client = ScriptedLLM(world, ledger=led)
    c = HookContract(**FOREVER)
    inputs = StoryInputs(story_id="test_forever", title=c.title, facts=ep02_facts, protagonist="Steven Rothstein",
                         words=(100, 400), champion=T.CHAMP, hook_contract=c, thumbnail=c.thumbnail_text,
                         promise=c.promise)

    def gate(out, sp, dp, eng):
        return {"status": "LOCKED", "blockers": [], "edits": []}
    eng = StoryEngine(client, inputs, tmp_path / "out", mode="lean", ledger=led, gate=gate,
                      qual_cache=tmp_path / "qual.json", champions=tmp_path / "champions.json")
    terms = image_terms(c, eng.cfg.contract_facts)
    assert terms == ["seat", "counter", "bag"], terms   # "booked" is a state, not the picture
    r = eng.run()
    assert r.script is not None, (r.status, r.reasons)
    by = {}
    for x in client.calls:
        by.setdefault(x["agent"].split(".")[0] + "." + x["agent"].split(".")[1], []).append(x["prompt"])
    for agent in ("material.mine", "architect.e1", "moments.hooks", "moments.open", "draft.author"):
        assert any("PACKAGING CONTRACT" in p for p in by[agent]), agent
    # the design left the seat and Bag out of Q1: one repair round put them in
    assert any(x["agent"].endswith(".fix1") for x in client.calls)
    assert any("seat" in b for b in eng.arch.sequences[0].beats) and "forever" in eng.arch.promise_terms
    # only the hook that shows the picture competed
    assert set(eng.tourneys["hooks"]["candidates"].values()) == {seat_hook}   # one per writer
    assert any(n.startswith("hook ") and "dropped:" in n and "contract:" in n for n in eng.log)
    rep = json.loads((tmp_path / "out" / "contract_report.json").read_text())
    assert rep["contract"]["title"] == c.title and rep["image_terms"] == terms
    assert rep["design_problems"] == [] and rep["kept"], rep["problems"]
    # checkpoints a contract changes are keyed to it: another contract never replays this one's design or hooks
    ck = {p.name for p in (tmp_path / "out").rglob("*.json")}
    assert any(n.startswith(f"03_arch_protagonist_{eng.ctag()}") for n in ck), sorted(ck)[:20]
    assert any(n.startswith(f"04_protagonist_{eng.ctag()}_hooks") for n in ck)


# ---------------------------------------------------------------- the run: packaging in the angle stage

def ctx_for(tmp_path, overrides=None, ledger=None) -> StageContext:
    w = tmp_path / "stages" / "angle" / "work"
    w.mkdir(parents=True, exist_ok=True)
    return StageContext(run_dir=tmp_path, stage="angle", work=w, inputs={}, overrides=overrides or {}, topic="salad oil",
                        ledger=ledger, say=lambda *_: None)


def decision():
    from studio.script_engine.angle import AngleCandidate, AngleDecision, Saturation
    ch = AngleCandidate(id="A1", title="The Weekend Wall Street Paid for Strangers", thumbnail="WHO PAYS? + a clock",
                        angle="The Exchange decides over a weekend whether to pay Haupt's customers.", not_the_default="",
                        person="Keith Funston", protagonist="New York Stock Exchange", consequence="its order",
                        primary_documents=["the suspension notice"], central_question="Why pay?", midpoint_flip="",
                        takeaway="", search_query="", risk="")
    sat = Saturation(works=[], default_story="a man filled tanks with water / AmEx lost money", saturated=True,
                     gaps=["the Exchange"])
    return AngleDecision(topic="salad oil", slug="salad_oil", chosen=ch, rationale="", score=1.0, ranking=[],
                         taken_checks={}, saturation=sat)


def research_stub(n=len(SALAD)):
    def fn(ctx, angle):
        f = ctx.work / "research" / "facts.json"
        f.parent.mkdir(parents=True, exist_ok=True)
        f.write_text(json.dumps({"facts": [{"id": i, "fact": t, "status": s} for i, s, t in SALAD[:n]],
                                 "do_not_say": [], "conflicts": []}))
        return f
    return fn


PACKAGES = [
    {"promise": "Allied's Bayonne tanks held water under a skin of oil, and lenders took receipts for oil.",
     "title": "Why Were the Oil Tanks Full of Water?", "thumbnail": {"image": "A Bayonne oil tank full of water",
                                                                    "text": "WATER, NOT OIL"},
     "click_reason": "a tank of oil that is water", "protagonist": "Allied", "fact_ids": ["F2", "F4"]},
    {"promise": "The Exchange suspended Ira Haupt in November 1963.", "title": "A Broker Was Suspended",
     "thumbnail": {"image": "a notice", "text": ""}, "click_reason": "news", "protagonist": "NYSE", "fact_ids": ["F5"]},
]


class FakeLLM:
    """The run's provider in tests: generation returns PACKAGES; the judge prefers the package with tanks in it.
    Every call costs $0.001 in the run's ledger, under the agent the caller named."""

    def __init__(self, ledger):
        self.ledger, self.calls = ledger, []

    def structured(self, *, system, prompt, schema, agent, **kw):
        self.calls.append((agent, prompt))
        self.ledger.log(agent=agent, usd=0.001)
        if schema.__name__ == "CandidateSet":
            return schema.model_validate({"candidates": PACKAGES})
        a, b = prompt.split("PACKAGE A")[1].split("PACKAGE B")
        w = "A" if "tank" in a.lower() and "tank" not in b.lower() else "B" if "tank" in b.lower() else "tie"
        return schema.model_validate({k: w for k in ("curiosity", "concreteness", "stakes", "novelty", "payoff",
                                                     "demonetization", "winner")} | {"reason": "tanks"})


@pytest.fixture
def run_world(monkeypatch):
    llms = []

    def factory(ctx):
        llms.append(FakeLLM(ctx.ledger))
        return llms[-1]
    monkeypatch.setattr(PR, "LLM_FACTORY", factory)
    monkeypatch.setattr(PR, "RESEARCH_FN", research_stub())
    return llms


def test_the_angle_stage_packages_the_chosen_story_and_the_contract_reaches_angleout(tmp_path, run_world):
    led = StageLedger(tmp_path / "costs.jsonl", {}, 10.0)
    ctx = ctx_for(tmp_path, {"story_reserve_usd": 5.0}, led)
    out = AngleOut(topic="salad oil", angle_id="A1", title="The Weekend Wall Street Paid for Strangers", brief="b")
    res = PR.package(ctx, out, decision())
    assert res.status == READY, res.reasons
    c = HookContract.model_validate(res.hook_contract)
    assert c.title == "Why Were the Oil Tanks Full of Water?" and res.title == c.title
    assert c.fact_ids == ["F17", "F33"]          # the FactBase's own ids, not the tournament's positions
    assert "tanks" in c.promise_terms and c.source == "ideation/paid"
    agents = [a for a, _ in run_world[0].calls]
    assert agents[0] == "angle.ideation.generate" and "angle.ideation.judge" in agents
    assert {r["stage"] for r in led.rows} == {"angle"}          # all of it in the run's ledger, under the angle stage
    gen = run_world[0].calls[0][1]
    assert "THE STORY IS CHOSEN" in gen and "Haupt's customers" in gen   # packages of this story, not new stories
    rec = json.loads(res.packaging.resolve(tmp_path).read_text())
    assert rec["decision"]["status"] == "GO" and {x["id"] for x in rec["candidates"]} == {"A", "P1", "P2"}
    assert res.research is not None and res.research.intact(tmp_path)


def test_packaging_never_eats_the_storys_minimum(tmp_path, run_world):
    """auto: with only the story's minimum left, packaging ranks the angle stage's own package offline ($0)."""
    led = StageLedger(tmp_path / "costs.jsonl", {}, 5.5)
    ctx = ctx_for(tmp_path, {"story_reserve_usd": 5.45}, led)
    res = PR.package(ctx, AngleOut(topic="salad oil", brief="b"), decision())
    assert not run_world and led.spent() == 0
    assert any("offline ranking" in n for n in res.notes)
    rec = json.loads(res.packaging.resolve(tmp_path).read_text())
    assert [x["id"] for x in rec["candidates"]] == ["A"] and rec["ranker"] == "offline"
    if res.status == BLOCKED:  # was: "research cannot carry any package", when nothing else was allowed to compete
        assert "only the angle's own package competed" in res.reasons[0] and "--budget" in res.reasons[0]


def test_no_go_stops_the_run_blocked_with_the_reason(tmp_path, monkeypatch, run_world):
    monkeypatch.setattr(PR, "RESEARCH_FN", research_stub(2))   # two facts cannot carry a video
    ctx = ctx_for(tmp_path, {"story_reserve_usd": 0}, StageLedger(tmp_path / "costs.jsonl", {}, 10.0))
    res = PR.package(ctx, AngleOut(topic="salad oil", brief="b"), decision())
    assert res.status == BLOCKED and res.hook_contract is None
    assert "NO_GO" in res.reasons[0] and "2 facts" in res.reasons[0]


def test_repackage_gets_exactly_one_retry(tmp_path, monkeypatch, run_world):
    from studio.ideation import stage as IS
    from studio.ideation.schemas import GoDecision
    real, seen = IS.decide, []

    def decide(ranking, ctx):
        seen.append([r.candidate.id for r in ranking])
        if len(seen) == 1:
            return GoDecision(go=False, status="REPACKAGE", reasons=["winner A: novelty 0.10 < 0.35"])
        return real(ranking, ctx)
    monkeypatch.setattr(IS, "decide", decide)
    ctx = ctx_for(tmp_path, {"story_reserve_usd": 0}, StageLedger(tmp_path / "costs.jsonl", {}, 10.0))
    res = PR.package(ctx, AngleOut(topic="salad oil", brief="b"), decision())
    assert res.status == READY and len(seen) == 2
    gens = [p for a, p in run_world[0].calls if a == "angle.ideation.generate"]
    assert len(gens) == 2 and "already failed" in gens[1]
    assert "round2" in res.packaging.path and any(i.startswith("R") for i in seen[1])

    # REPACKAGE twice: BLOCKED, with what to do
    monkeypatch.setattr(IS, "decide", lambda r, c: GoDecision(go=False, status="REPACKAGE", reasons=["still no"]))
    res2 = PR.package(ctx_for(tmp_path / "b", {"story_reserve_usd": 0}, StageLedger(tmp_path / "c.jsonl", {}, 10.0)),
                      AngleOut(topic="salad oil", brief="b"), decision())
    assert res2.status == BLOCKED and "one repackaging round" in res2.reasons[0]
    assert "packaging: off" in res2.reasons[1]


def test_a_given_contract_and_the_story_stage_passes_it_to_the_engine(tmp_path, monkeypatch):
    from studio.run import story_v4 as SV
    f = tmp_path / "hook_contract.json"
    f.write_text(salad_contract().model_dump_json())
    out = PR.given(ctx_for(tmp_path), AngleOut(topic="salad oil", brief="b"), f)
    assert out.hook_contract["title"] == "The Oil Tanks That Held Seawater" and out.title == out.hook_contract["title"]
    nogo = tmp_path / "ideation.json"
    nogo.write_text(json.dumps({"candidates": [], "decision": {"status": "NO_GO", "reasons": ["thin"]}, "contract": None}))
    assert PR.given(ctx_for(tmp_path), AngleOut(topic="x"), nogo).status == BLOCKED

    seen = {}

    class Engine:
        def __init__(self, client, inputs, out, **kw):
            seen["inputs"], seen["out"] = inputs, out

        def run(self):
            from studio.story.pipeline import Result
            return Result("NEEDS_REPAIR", ["stub"], "draft")
    import studio.story.pipeline as SP
    monkeypatch.setattr(SP, "StoryEngine", Engine)
    monkeypatch.setattr(SV, "CLIENT_FACTORY", lambda *a: None)
    facts = research_stub()(ctx_for(tmp_path), None)
    out = out.model_copy(update={"research": out.research})
    sctx = StageContext(run_dir=tmp_path, stage="story", work=tmp_path / "stages/story/work", inputs={"angle": out},
                        overrides={"no_preflight": True, "facts": str(facts), "budget_usd": 50}, topic="salad oil",
                        ledger=StageLedger(tmp_path / "run.jsonl", {}, 60.0), say=lambda *_: None)
    sctx.work.mkdir(parents=True, exist_ok=True)
    SV.run_story(sctx, out)
    x = seen["inputs"]
    assert x.hook_contract.title == "The Oil Tanks That Held Seawater"
    assert (x.title, x.thumbnail) == ("The Oil Tanks That Held Seawater", "$100 million of water")
    with_c = seen["out"].name
    SV.run_story(sctx, out.model_copy(update={"hook_contract": None}))
    assert seen["inputs"].hook_contract is None and seen["out"].name != with_c   # the contract keys the engine dir


def test_the_story_stage_reads_the_angle_stages_research(tmp_path, monkeypatch):
    from studio.run import story_v4 as SV
    import studio.story.pipeline as SP
    seen = {}

    class Engine:
        def __init__(self, client, inputs, out, **kw):
            seen["facts"] = inputs.facts

        def run(self):
            from studio.story.pipeline import Result
            return Result("NEEDS_REPAIR", ["stub"], "draft")
    monkeypatch.setattr(SP, "StoryEngine", Engine)
    monkeypatch.setattr(SV, "CLIENT_FACTORY", lambda *a: None)
    monkeypatch.setattr(SV, "research_facts", lambda *a: pytest.fail("the story stage researched again"))
    f = research_stub()(ctx_for(tmp_path), None)
    from studio.run.contracts import Artifact
    ang = AngleOut(topic="salad oil", brief="b", research=Artifact.of(f, tmp_path))
    sctx = StageContext(run_dir=tmp_path, stage="story", work=tmp_path / "w", inputs={"angle": ang},
                        overrides={"no_preflight": True, "budget_usd": 50}, topic="salad oil",
                        ledger=StageLedger(tmp_path / "run.jsonl", {}, 60.0), say=lambda *_: None)
    sctx.work.mkdir(parents=True, exist_ok=True)
    SV.run_story(sctx, ang)
    assert set(seen["facts"].facts) == {i for i, _, _ in SALAD}


def test_an_angle_output_saved_before_packaging_keeps_its_key():
    """A run started before packaging (runs/salad_oil) must not repay its story stage on resume."""
    from studio.run.orchestrator import key_dump
    old = {"status": "READY", "reasons": [], "issues": [], "notes": [], "topic": "t", "angle_id": "A1",
           "title": "x", "brief": "b", "decision": None}
    assert key_dump(AngleOut.model_validate(old)) == old


def test_a_no_go_ends_the_whole_run_blocked(tmp_path, monkeypatch, run_world):
    from studio.run import pipeline as P
    from studio.run.orchestrator import Orchestrator
    from studio.run.store import RunStore
    from studio.script_engine import angle as SA
    monkeypatch.setattr(PR, "RESEARCH_FN", research_stub(2))
    monkeypatch.setattr(P, "_script_engine", lambda ctx: (None, None, None))
    monkeypatch.setattr(SA.AngleStage, "__init__", lambda self, *a, **k: None)
    monkeypatch.setattr(SA.AngleStage, "run", lambda self, topic: decision())
    ov = {"budget": {"total": 10.0}, "stages": {"angle": {"story_reserve_usd": 0}}}
    store = RunStore.create("salad oil", root=tmp_path / "runs", overrides=ov)
    res = Orchestrator(P.target_dag(), store, ov, say=lambda *_: None).run()
    assert res.status == BLOCKED and any("NO_GO" in r for r in res.reasons), res.reasons


def test_packaging_off_is_the_old_angle_stage(tmp_path, monkeypatch):
    from studio.run import pipeline as P
    from studio.script_engine import angle as SA
    monkeypatch.setattr(P, "_script_engine", lambda ctx: (None, None, None))
    monkeypatch.setattr(SA.AngleStage, "__init__", lambda self, *a, **k: None)
    monkeypatch.setattr(SA.AngleStage, "run", lambda self, topic: decision())
    monkeypatch.setattr(PR, "package", lambda *a: pytest.fail("packaged with packaging: off"))
    out = P.Angle().run(ctx_for(tmp_path, {"packaging": "off"}))
    assert out.hook_contract is None and out.title == "The Weekend Wall Street Paid for Strangers"

