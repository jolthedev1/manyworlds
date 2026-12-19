"""QC send-backs to the shot planner (studio/planner/repair.py): each finding becomes concrete search constraints, a
second attempt is a different plan that addresses the finding, and an impossible constraint is relaxed in the
search's defined order and reported, never a crash. The episode is ep01 with the synthetic library from
tests/test_shot_planner.py (planning reads text, not pixels)."""
from __future__ import annotations

import json

import pytest

from studio.editorial.variety import load_rules
from studio.planner.intent import assign_mechanisms
from studio.planner.model import DiagramModel, ElementDef, StateDef
from studio.planner.plan import plan_shots
from studio.planner.repair import Repairs, UnitRepair, derive, fill, from_issues, read_min
from studio.planner.search import Planner
from studio.planner.units import make_units
from studio.planner.intent import extract
from studio.run.contracts import SendBack
from tests.test_shot_planner import episode

R = load_rules()
QUIET = dict(beam=4, repair_rounds=0, embed=False, say=lambda *_: None)


@pytest.fixture(scope="module")
def base(tmp_path_factory):
    tmp = tmp_path_factory.mktemp("rep")
    inp = episode(tmp)
    sp, _ = plan_shots(inp, **QUIET)
    return tmp, sp


def _again(tmp, sp, issues, **kw):
    inp = episode(tmp)
    return plan_shots(inp, issues=issues, previous=[s.model_dump() for s in sp.shots], **{**QUIET, **kw})


def _issue(check, beat=None, at=None, msg="x"):
    return SendBack(check=check, severity="major", message=msg, send_back_to="shots", beat_id=beat, at_seconds=at)


def _shot(sp, sid):
    return next(s for s in sp.shots if s.id == sid)


def test_each_finding_maps_to_a_concrete_constraint(base, tmp_path):
    _, sp = base
    inp = episode(tmp_path)
    units = make_units(inp)
    extract(inp, units)
    prev = [s.model_dump() for s in sp.shots]
    g = next(s for s in sp.shots if s.kind == "graphic" and s.id != "end")
    pic = next(s for s in sp.shots if s.asset and s.asset.startswith("photo:"))

    def one(check, sid, **kw):
        rs = derive(_issue(check, sid, **kw), units, prev, R)
        assert len(rs) == 1 and rs[0].unit == sid, (check, rs)
        return rs[0]
    r = one("too_short", g.id)
    assert r.ban_moves == [g.move] and r.max_read_s == round(next(u for u in units if u.id == g.id).dur, 2)
    r = one("darkspace", g.id)
    assert r.ban_components == [g.component] and r.min_fill > fill_of(g)
    r = one("static_hold", g.id)
    assert r.ban_moves == [g.move] and r.needs_change
    r = one("legibility", g.id)
    assert r.ban_components == [g.component]
    r = one("asset_reuse", pic.id)
    assert r.ban_assets == [pic.asset]
    r = one("number_sync", g.id)
    assert r.ban_moves == [g.move]
    # a time and no beat: the unit under that time
    r = derive(_issue("too_short", None, at=g.start + 0.1), units, prev, R)[0]
    assert r.unit == g.id
    # a window finding: the family the message names is banned on every other unit of it in the stretch
    fam = g.family
    rs = derive(_issue("variety_share", at=0.0, msg=f"0:00-2:00: {fam} fills up to 60% of a 2-minute window (cap 45%)"),
                units, prev, R)
    mine = [s.id for s in sp.shots if s.family == fam and s.start < 120 and s.id != "end"]
    assert rs and all(x.ban_families == [fam] for x in rs) and [x.unit for x in rs] == (mine[1::2] or mine[:1])


def fill_of(s):
    from studio.planner.repair import _fill_of_shot
    return _fill_of_shot(s.model_dump())


@pytest.mark.parametrize("check", ["too_short", "darkspace", "static_hold", "legibility", "number_sync",
                                   "template_repetition"])
def test_a_second_attempt_is_a_different_plan_that_addresses_the_finding(base, check):
    tmp, sp = base
    g = next(s for s in sp.shots if s.kind == "graphic" and s.id != "end" and s.family != "mechanism"
             and s.start > 30)
    sp2, _ = _again(tmp, sp, [_issue(check, g.id)])
    new = _shot(sp2, g.id)
    assert (new.move, new.component, new.asset) != (g.move, g.component, g.asset), check
    assert "repairs QC " + check in new.reason
    rep = sp2.stats["repairs"][0]
    if rep["ban_moves"]:
        assert new.move not in rep["ban_moves"]
    if rep["ban_components"]:
        assert (new.component or new.kind) not in rep["ban_components"]
    if rep["min_fill"] is not None:
        assert fill_of(new) >= rep["min_fill"]
    if rep["max_read_s"] is not None:
        from studio.planner.moves import Cand
        c = Cand(new.move, new.family, new.kind, new.component, new.props, new.asset, [], 0, "", media=new.media)
        assert read_min(c) <= rep["max_read_s"]
    assert not any("relaxed repair" in v for v in sp2.violations)


def test_a_picture_finding_bans_the_picture_there(base):
    tmp, sp = base
    pic = next(s for s in sp.shots if s.asset and s.asset.startswith("photo:") and s.start > 30)
    sp2, _ = _again(tmp, sp, [_issue("visual_reuse", pic.id)])
    assert _shot(sp2, pic.id).asset != pic.asset


def test_an_anachronistic_picture_is_replaced_there(base):
    tmp, sp = base
    pic = next(s for s in sp.shots if s.asset and s.asset.startswith("photo:") and s.start > 30)
    sp2, _ = _again(tmp, sp, [_issue("era_mismatch", pic.id)])
    assert _shot(sp2, pic.id).asset != pic.asset
    assert pic.asset not in {s.asset for s in sp2.shots}      # nowhere else in the film either


def test_era_mismatch_routes_to_shots_but_its_minor_grade_does_not():
    from studio.run.pipeline import CHECK_OWNER, UNROUTED_MINOR
    assert CHECK_OWNER["era_mismatch"] == "shots" and "era_mismatch" in UNROUTED_MINOR


def test_constraints_are_derived_once_against_the_plan_qc_saw(base, tmp_path):
    tmp, sp = base
    g = next(s for s in sp.shots if s.kind == "graphic" and s.id != "end" and s.start > 30)
    store = tmp_path / "repairs.json"
    first = [_issue("legibility", g.id)]
    sp2, _ = _again(tmp, sp, first, repairs_store=store)
    # round 2: a second finding arrives; the first is NOT re-derived against the repaired plan (which would ban
    # the replacement instead of the original)
    sp3, _ = _again(tmp, sp2, first + [_issue("too_short", "u010")], repairs_store=store)
    reps = sp3.stats["repairs"]
    assert reps[0]["ban_components"] == [g.component]
    assert _shot(sp3, g.id).component != g.component
    assert len(json.loads(store.read_text())) == 2


def test_an_impossible_repair_is_relaxed_in_order_and_reported(base, tmp_path):
    """Every family banned at a unit: nothing can satisfy it; the search relaxes `repair` and says so."""
    tmp, sp = base
    inp = episode(tmp_path)
    units = make_units(inp)
    extract(inp, units)
    fams = ["mechanism", "number", "world", "evidence", "punctuation", "people", "time", "data", "place", "footage",
            "scale", "illustration"]
    u = units[12]
    reps = Repairs([UnitRepair(u.id, "static_hold", "test", ban_families=fams + [s.family for s in sp.shots])], units, R)
    P = Planner(inp, units, R, beam=4, repairs=reps)
    final = P.run()
    assert any(b == "repair" and w == u.id for _, b, w in final.relaxed), final.relaxed
    assert any(f"{u.id}: relaxed" in x and "repair" in x for x in P.log)


def test_a_unit_whose_every_candidate_is_banned_never_crashes(tmp_path):
    """The lint repair rounds can ban every (unit, move) a unit has: the search relaxes `banned` and reports it
    (it used to raise 'no candidate at all')."""
    inp = episode(tmp_path)
    units = make_units(inp)
    extract(inp, units)
    probe = Planner(inp, units, R, beam=4)
    u = units[5]
    banned = {(u.idx, c.move) for c in probe.static[u.idx]} | {(u.idx, "diagram_change"), (u.idx, "diagram_punch"),
                                                              (u.idx, "diagram_full"), (u.idx, "diagram_compare")}
    final = Planner(inp, units, R, beam=4, banned=banned).run()
    assert len(final.picks) == len(units)
    assert any(b == "banned" and w == u.id for _, b, w in final.relaxed), final.relaxed


def test_a_unit_with_no_candidate_at_all_gets_a_fallback_card(tmp_path):
    inp = episode(tmp_path)
    units = make_units(inp)
    extract(inp, units)
    P = Planner(inp, units, R, beam=4)
    P.static[3] = []                       # nothing for this line
    P.inp = inp
    import studio.planner.search as S
    real = S.diagram_candidates
    S.diagram_candidates = lambda *a, **k: [] if a[2].idx == 3 else real(*a, **k)
    try:
        final = P.run()
    finally:
        S.diagram_candidates = real
    pick = next(p for p in final.picks if p.unit == 3)
    assert pick.cand.component == "title_card" and any(b == "no_candidate" for _, b, _ in final.relaxed)


def test_a_state_that_adds_nothing_does_not_crash_the_mechanism_pass(tmp_path):
    """A spine state that only changes emphasis (no new element) used to raise IndexError (st.adds[0])."""
    inp = episode(tmp_path)
    inp.diagram = DiagramModel(component="spine_diagram", name="t", spec={},
                               elements={"bank": ElementDef("bank", ["bank"], "bank", "bank")},
                               states=[StateDef("S1", "the bank", ["bank"], ["bank"]),
                                       StateDef("S2", "miles pay", [], ["miles"], accent="bank"),
                                       StateDef("S3", "nothing named", [], ["lenders"])])
    units = make_units(inp)
    for u in units:
        u.intent.mechanism = None
    assign_mechanisms(inp, units)
    ev = {u.intent.mechanism.state: u.intent.mechanism for u in units if u.intent.mechanism}
    assert "S2" in ev and ev["S2"].element == "bank"           # the state's accent
    assert "S3" in ev and ev["S3"].element == ""               # neither: no element, no crash


def test_a_picture_naming_another_company_is_ruled_out(tmp_path):
    """The worlds-slice review: "a United bankruptcy" was illustrated with a "Goldman Sachs HQ, 2024" photo. A
    picture that names one company may not illustrate a line naming another unless a fact of the line's paragraph
    links them; a picture naming the line's own company, or nobody, stays."""
    from studio.planner.model import Asset
    inp = episode(tmp_path)
    inp.assets.append(Asset(id="p_hq", kind="photo", file=tmp_path / "hq.jpg", text="Goldman Sachs HQ, 2024",
                            credit="Test", year=2024, width=1920, height=1080))
    units = make_units(inp)
    extract(inp, units)
    P = Planner(inp, units, R, beam=1)
    at = lambda s: next(u for u in units if s in u.display)  # noqa: E731
    offered = lambda u, aid: any(c.asset == f"photo:{aid}" for c in P.static[u.idx])  # noqa: E731
    bankrupt = at("a United bankruptcy")
    assert not offered(bankrupt, "p_hq") and not offered(bankrupt, "p_goldman")
    assert "goldman" in P.M.entity_conflict(bankrupt, next(a for a in inp.assets if a.id == "p_hq"))
    lend = at("Goldman Sachs, Morgan Stanley and Barclays")
    assert P.M.entity_conflict(lend, next(a for a in inp.assets if a.id == "p_hq")) == ""
    assert P.M.entity_conflict(bankrupt, next(a for a in inp.assets if a.id == "p_parked")) == ""   # United's own
    assert P.M.entity_conflict(bankrupt, next(a for a in inp.assets if a.id == "p_cabin")) == ""    # names nobody


def test_an_authors_cue_counts_in_story_order_so_a_flash_forward_does_not_build_the_diagram_backwards(tmp_path):
    """The salad-oil back half cued S3 twice, on the cold open's first line and again in the body. The first cue
    fired S3 before S1 and S2, so the diagram was built from S3 and its earlier states could never play."""
    inp = episode(tmp_path)
    inp.diagram = DiagramModel(component="spine_diagram", name="t", spec={},
                               elements={"bank": ElementDef("bank", ["bank"], "bank", "bank")},
                               states=[StateDef("S1", "a", ["bank"], []), StateDef("S2", "b", [], []),
                                       StateDef("S3", "c", [], [])])
    units = make_units(inp)
    for u in units:
        u.intent.mechanism = None
    first = lambda u: next(s for s in inp.sentences if s.id in u.sentences)  # noqa: E731
    cued = {}
    for k, st in ((0, "S3"), (10, "S1"), (20, "S2"), (30, "S3")):
        first(units[k]).spine_cue = st
        cued.setdefault(st, []).append(first(units[k]).id)
    assign_mechanisms(inp, units)
    fired = {u.intent.mechanism.state: u for u in units if u.intent.mechanism}
    assert sorted(fired) == ["S1", "S2", "S3"]
    assert fired["S1"].idx < fired["S2"].idx < fired["S3"].idx
    assert cued["S3"][1] in fired["S3"].sentences                 # the body's cue, not the cold open's
