"""Round 12 of the spine sweep: a cut-in's cropped dimmed rest never dominates the frame (dim_dominates), an icon hung
on a word or a lock on what it locks never floats off it (adrift) nor bites into its plate (overlap), a wide hold
gives its grown names back before the cut (RELEASE_S), and a cut-in neither fades most of the drawing (SPOT_OUT_MAX)
nor leans as geometry_qc reads it (ink_lean: the kit's own balance_stats on the drawing the layout model draws)."""
from __future__ import annotations

import copy
import json
from pathlib import Path

from studio.diagrams import validate_story
from studio.editorial import geometry_qc as G
from studio.planner.inputs import actor_closeups
from studio.schemas import diagram_layout as L
from studio.schemas.diagram import DiagramSpec

ROOT = Path(__file__).resolve().parent.parent
FOREVER = json.loads((ROOT / "examples/ep02_aairpass/forever_scale.diagram.json").read_text())
CASES = json.loads((ROOT / "fixtures/evals/diagram/kit_balance_cases.json").read_text())["cases"]


def spec(d=FOREVER) -> DiagramSpec:
    return DiagramSpec.model_validate(copy.deepcopy(d))


def closeups(d=FOREVER) -> DiagramSpec:
    return L._compiled(DiagramSpec.model_validate(actor_closeups(copy.deepcopy(d))[0]))


def _with(**moves) -> dict:
    d = copy.deepcopy(FOREVER)
    for e in d["elements"]:
        e.update(moves.get(e["id"], {}))
    return d


def test_a_cut_in_whose_cropped_dimmed_rest_dominates_is_refused():
    # u075: the seats lit in S7 at 1.43x; the post, beam and base cropped into grey slabs around two small seats
    cs = closeups()
    ids = ("seat1", "seat2")
    placed = L.layout(cs, "S7", spot=ids)
    u075 = [1268.4, 724.3, 1.428]
    assert L.dim_dominates(placed, u075, set(ids), L.spot_kept(cs, ids))
    key = next(k for k in cs.foci if k.split("|")[0] == "spot_seat1+seat2_s7")
    rest = L.camera_of(cs, next(s for s in cs.states if s.name == "S7"))[1]
    assert cs.foci[key] == rest  # the light plays on the wide view instead
    cs.foci[key + "|out=card"] = u075  # a hand-set (or stale) cut-in is flagged
    assert any(i.kind == "dim_dominates" for i in L.dim_dominates_issues(cs))
    assert not [i for i in L.dim_dominates_issues(closeups()) if i.kind == "dim_dominates"]


def test_a_lock_floats_off_the_word_it_hangs_on():
    # u068/u076: the lock under the infinity sign sat 64px below its ink, attached to nothing the eye can see
    old = spec(_with(lock_forever={"dy": 140}))
    assert [i.a for i in L.adrift_issues(old)] == ["lock_forever"]
    assert not L.adrift_issues(spec())
    # measured to the sign's ink, not its line box (the box runs 32px past the sign)
    w = L.layout(L._compiled(spec()), "S7")["infinity"].words[0]
    assert L.word_ink(w)[3] < w.box[3] - 20


def test_a_lock_touches_what_it_locks_but_never_bites_its_plate():
    old = spec(_with(lock_price={"dx": -150}))  # u068: the price lock 46px into the $1M+ tag
    bite = [i for i in L.shape_issues(old) if i.kind == "overlap"]
    assert [(i.a, i.b) for i in bite] == [("lock_price", "tag")] and "bites" in bite[0].msg
    assert not [i for i in L.shape_issues(spec()) if i.kind == "overlap"]  # (the chain's lock by its latch: one anchor)


def test_the_story_hangs_its_locks_on_what_they_lock():
    story = json.loads((ROOT / "examples/ep02_aairpass/forever_scale.story.json").read_text())
    figs = json.loads((ROOT / "fixtures/evals/diagram/ep02_figures.json").read_text())
    out, problems = validate_story(story, figs)
    assert out is not None and not problems
    assert not L.adrift_issues(out) and not [i for i in L.shape_issues(out) if "bites" in i.msg]


def test_a_cut_in_never_fades_most_of_the_drawing():
    cs = closeups()
    names = {s.name.lower(): s.name for s in cs.states}
    for k, f in cs.foci.items():
        key, gone, _ = L.spot_parse(k)
        if not key.startswith("spot") or not gone:
            continue
        ids = tuple(key.split("_", 1)[1].rsplit("_", 1)[0].split("+"))
        placed = L.layout(cs, names[key.rsplit("_", 1)[1]], probe_tags={i: L.tag_name(i) for i in ids},
                          spot=ids if key.startswith("spot_") else ())
        kept = L.spot_kept(cs, ids)
        rest = [i for i, q in placed.items() if i not in kept and not q.faint and q.content]
        # the drawing's content parts: a flow fading with its source is no part of the budget (round 20)
        assert len(set(gone) & set(rest)) <= L.SPOT_OUT_MAX * len(rest), k


def test_a_wide_hold_gives_its_grown_names_back_before_the_cut():
    tsx = (ROOT / "renderer/src/kit/stage/SpineDiagram.tsx").read_text()
    assert f"const RELEASE_S = {L.RELEASE_S};" in tsx
    assert "const release = spot && !cutIn ?" in tsx
    assert "litC(id) * release" in tsx and "(growS - 1) * litC(growRoot.id) * release" in tsx


def test_both_lopsided_checks_agree_on_real_frames():
    # three rendered ep02 frames, one the kit flags (r10 u074: the latch cut-in framed high), two it passes (a wide
    # view, a wide hold): geometry_qc on the render and ink_lean on the drawing the layout model draws agree
    assert {c["kit_lopsided"] for c in CASES} == {True, False} and len(CASES) == 3
    cs = closeups()
    for c in CASES:
        g = c["geometry"]
        kit = bool(G.balance_findings(c["beat"], g, c["frame"], fps=30))
        assert kit == c["kit_lopsided"], c["id"]
        if c["spot"]:
            ids = tuple(c["light"])
            mine = L.cutin_lean(cs, c["state"], ids, c["spot"].startswith("spot_"), c["camera"], set(c["gone"]))[0]
        else:
            mine = L.ink_lean(L.layout(cs, c["state"]), c["camera"], L.state_lit(cs, c["state"]))[0]
        assert mine == kit, c["id"]


def test_ink_lean_uses_the_kits_numbers(monkeypatch):
    placed = {"a": L.Placed("a", "token", (200, 300, 600, 500), 1.0, shapes=[(200, 300, 600, 500)])}
    assert L.ink_lean(placed, [960, 540, 1.0])[0]  # one block far left: it leans
    monkeypatch.setattr(G, "BALANCE_OFF", 0.9)
    monkeypatch.setattr(G, "BALANCE_MARGIN", 99.0)
    assert not L.ink_lean(placed, [960, 540, 1.0])[0]


SALAD = json.loads((ROOT / "fixtures/evals/diagram/salad_spot_pairs.json").read_text())


_CS: dict = {}


def _salad() -> DiagramSpec:
    if "s" not in _CS:
        _CS["s"] = closeups(SALAD["spec"])
    return _CS["s"]


def _spot_props(st: str, key: str) -> dict:
    rest = next(s.focus for s in _salad().states if s.name == st)
    ids = key.split("|")[0].split("_", 1)[1].rsplit("_", 1)[0].split("+")
    return {"state": st, "from_state": st, "focus": rest, "from_focus": rest, "light": ids}


def test_a_spotlight_after_a_cut_in_continues_it_instead_of_jumping():
    # two pushes on neighbouring actors of one state, each opened from the resting camera, cut as a jump (cut_qc
    # join_jump); continued from the last cut-in's camera (spot_follow: from_focus = its spot focus) they do not
    cs = _salad()
    for st, a, b in (("S3", "spot_exchange+haupt_s3", "spot_banks+exchange_s3"),
                     ("S6", "spot_haupt_s6", "spot_customers+haupt_s6")):
        ka = next(k for k in cs.foci if k.split("|")[0] == a)
        pa, pb = _spot_props(st, ka), _spot_props(st, b)
        assert L.cams_jump(L.shot_cams(cs, pa)[1], L.shot_cams(cs, pb)[0])
        fb = L.spot_follow(cs, pa, pb)
        assert fb["from_focus"] == ka and fb["light"] == pb["light"]
        first, last = L.shot_cams(cs, fb)
        assert first == L.shot_cams(cs, pa)[1] and not L.cams_jump(L.shot_cams(cs, pa)[1], first)
        assert last == cs.foci[L.shot_spot(cs, pb)]  # it still lands on its own cut-in, both lights kept
    # every spotlight pair of S3 and S6 back to back: none jumps once chained
    for st in ("S3", "S6"):
        keys = [k for k in cs.foci if k.startswith("spot") and k.split("|")[0].endswith("_" + st.lower())]
        for a in keys:
            pa = _spot_props(st, a)
            for b in keys:
                fb = L.spot_follow(cs, pa, _spot_props(st, b))
                assert L.shot_spot(cs, fb) == b
                assert not L.cams_jump(L.shot_cams(cs, pa)[1], L.shot_cams(cs, fb)[0]), (a, b)


def test_the_salad_spotlight_pairs_cut_clean_with_both_lights_kept():
    cs = _salad()
    P = SALAD["props"]
    for a, b in (("u063", "u064"), ("u116", "u117")):
        fb = L.spot_follow(cs, P[a], P[b])
        assert fb["light"] == P[b]["light"] and L.shot_spot(cs, fb) and L.shot_spot(cs, P[a])
        assert not L.cams_jump(L.shot_cams(cs, P[a])[1], L.shot_cams(cs, fb)[0])


def test_a_wide_hold_is_not_continued():
    cs = _salad()
    P = SALAD["props"]
    # customers lit on S3's resting camera: a wide hold (its push refused; u063's haupt cuts in since round 20)
    a = {**P["u063"], "accent": "customers", "light": ["customers"]}
    assert L.shot_cams(cs, a)[0] == L.shot_cams(cs, a)[1]
    assert L.spot_follow(cs, a, P["u064"]) == P["u064"]


def test_the_renderer_continues_a_cut_in_named_by_from_focus():
    tsx = (ROOT / "renderer/src/kit/stage/SpineDiagram.tsx").read_text()
    assert "const CARRY_S = 0.5" in tsx and L.CARRY_S == 0.5
    assert "const [fx0, fy0, fz0] = prev ??" in tsx  # opens on the last shot's camera
    assert "prevGone.has(e.id) ? 1 - carry" in tsx    # its faded parts come back
    assert "prevGrow && prevIds.includes(id) ? carry" in tsx  # its grown names shrink back


def test_a_drawing_lopsided_by_its_margins_away_from_its_subject_is_no_thirds_framing():
    # salad S3 (u044, geometry_qc lopsided): Friday on the left third, the weight 3% left, but the margins 475px left
    # and 172px right; the thirds exemption hid it
    cs = _salad()
    st = next(s for s in cs.states if s.name == "S3")
    name, f = L.camera_of(cs, st)
    lit = L.state_lit(cs, "S3")
    placed = L.layout(cs, "S3")
    off, left, right = L.balance(placed, f, lit)
    assert L._lopsided(off, left, right) and L._thirds(placed, f, lit, off)
    assert not L._thirds(placed, f, lit, off, left, right)
    assert any(i.kind == "lopsided" and i.state == "S3" for i in L.lopsided_issues(cs))
