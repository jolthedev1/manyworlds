"""The look: worlds, range rules and the world search (studio/look.py, brand_tokens look block)."""
from __future__ import annotations

import colorsys
import json
from pathlib import Path

import pytest

from studio import look
from studio.editorial.variety import load_rules

ROOT = Path(__file__).resolve().parents[1]


def _cut(n: int = 48, dur: float = 5.0) -> tuple[list[dict], list]:
    """A 4 min synthetic cut in three acts that leans on diagrams (the shape that made everything navy)."""
    cycle = [("diagram_full", "money_pipe", "graphic"), ("doc_pull", "doc_quote", "graphic"),
             ("diagram_change", "mechanism", "graphic"), ("chart_versus", "bar_chart", "graphic"),
             ("footage_full", "", "video"), ("diagram_punch", "money_pipe", "graphic"),
             ("hero_ink", "big_number", "graphic"), ("route", "route_map", "graphic")]
    shots = []
    for i in range(n):
        m, c, k = cycle[i % len(cycle)]
        shots.append({"id": f"s{i:02d}", "start": i * dur, "end": (i + 1) * dur, "move": m, "component": c, "kind": k})
    return shots, [(0.0, "one"), (80.0, "two"), (160.0, "three")]


def test_every_affinity_move_is_in_the_vocabulary_and_every_world_is_known():
    R = load_rules()
    rr = look.world_rules(R)
    vocab = {m for fam in R["families"].values() for m in fam}
    assert set(rr["affinity"]) <= vocab
    for move, aff in rr["affinity"].items():
        assert set(aff) <= set(look.WORLDS), move
        assert all(0 < v <= 1 for v in aff.values()), move
    assert set(rr["light_worlds"]) <= set(look.WORLDS)


def test_options_put_footage_on_the_street_and_unknown_moves_in_the_vault():
    S = look.LShot
    assert look.options(S("a", 0, 1, "footage_full", "", "video")) == {"street": 1.0}
    assert look.options(S("b", 0, 1, "", "route_map", "graphic")) == {"map": 1.0}
    assert look.options(S("c", 0, 1, "nonsense", "x", "graphic")) == {"vault": 1.0}
    assert "desk" in look.options(S("d", 0, 1, "doc_pull", "doc_quote", "graphic"))


def test_world_search_keeps_the_range_rules_on_a_diagram_heavy_cut():
    shots, chapters = _cut()
    assign, rep = look.assign_worlds(shots, chapters)
    assert set(assign) == {s["id"] for s in shots}
    assert rep["violations"] == []
    assert rep["light_share"] >= look.world_rules()["light_share_min"]
    assert max(rep["world_share"].values()) <= 0.45 + 1e-6
    assert len([w for w, v in rep["world_share"].items() if v > 0]) >= 3
    # every choice is one the shot allows
    for s in shots:
        assert assign[s["id"]] in look.options(look._shots([s], chapters)[0])
    # one set piece per act
    assert len(rep["set_pieces"]) == len(chapters)


def test_temperature_arc_and_fields():
    t = look.temperatures([(0, "a"), (60, "b"), (120, "c"), (180, "d")])
    assert t[0] < 0 < t[2] and t[2] == max(t)
    assert look.field_for(-0.9) == "cobalt"
    assert look.field_for(-0.2) == "bottle"
    assert look.field_for(0.3) == "amber"
    assert look.field_for(0.9) == "oxblood"
    assert look.field_for(0.9, last_act=True) == "bone"
    assert look.is_light("archive") and not look.is_light("vault")
    assert look.is_light("spotlight", "bone") and not look.is_light("spotlight", "cobalt")


def test_world_spec_specs_for_and_apply_worlds():
    with pytest.raises(ValueError):
        look.world_spec("moon")
    sp = look.world_spec("spotlight", temp=-0.8)
    assert sp["field"] == "cobalt"
    shots, chapters = _cut(16)
    assign, rep = look.assign_worlds(shots, chapters)
    specs = look.specs_for(assign, rep)
    plan = {"fps": 30, "beats": [{"id": s["id"], "start_frame": int(s["start"] * 30), "duration_frames": 150,
                                  "kind": s["kind"], "graphic": {"component": s["component"], "props": {}}} for s in shots]}
    look.apply_worlds(plan, specs)
    assert all(b["world"]["name"] == assign[b["id"]] for b in plan["beats"])
    assert sum(1 for b in plan["beats"] if b["world"].get("set_piece")) == len(rep["set_pieces"])


def test_lint_flags_an_all_vault_plan():
    shots, _ = _cut(48)
    plan = {"fps": 30, "stage": {"chapters": [{"start_frame": 0}]},
            "beats": [{"id": s["id"], "start_frame": int(s["start"] * 30), "duration_frames": 150, "kind": "graphic",
                       "graphic": {"component": "money_pipe", "props": {}}} for s in shots]}
    findings, stats = look.lint_worlds(plan)
    checks = {f.check for f in findings if f.severity == "major"}
    assert checks, findings
    assert stats.get("light_share", 0) == 0


def test_world_pressure_prefers_a_new_world_after_a_vault_run():
    from types import SimpleNamespace as NS
    C = lambda w: NS(world=w)
    P = look.WorldPressure()
    picks = tuple(NS(cand=C("vault"), start=i * 5.0, end=(i + 1) * 5.0) for i in range(12))
    assert P.score(picks, C("archive"), 60.0, 65.0) > P.score(picks, C("vault"), 60.0, 65.0)
    # a candidate with no world falls back to its best affinity
    assert P.world_of(NS(move="route", component="route_map", kind="graphic")) == "map"


def test_look_tokens_are_in_the_brand_and_the_generated_ts():
    tok = json.loads((ROOT / "studio/craft/brand_tokens.json").read_text())["look"]
    assert set(tok["worlds"]) == set(look.WORLDS)
    for key in ("type", "line", "accent_grammar", "grain", "corners", "motion", "caption", "sound"):
        assert key in tok["dna"], key
    gen = (ROOT / "renderer/src/kit/stage/brand.gen.ts").read_text()
    assert "LOOK_TOKENS" in gen


def _hue(hexc: str) -> float:
    r, g, b = (int(hexc.lstrip("#")[i:i + 2], 16) / 255 for i in (0, 2, 4))
    return colorsys.rgb_to_hls(r, g, b)[0] * 360


def test_one_accent_family_across_worlds():
    tok = json.loads((ROOT / "studio/craft/brand_tokens.json").read_text())["look"]
    lo, hi = tok["dna"]["accent_family_hue"]
    for name, w in tok["worlds"].items():
        if "accent" in w:
            assert lo <= _hue(w["accent"]) <= hi, (name, w["accent"])


def test_sequence_pairs_stay_in_the_vault():
    shots = [{"id": "a", "component": "bar_chart"}, {"id": "b", "component": "bar_chart"},
             {"id": "c", "component": "doc_quote"}, {"id": "d", "component": "doc_quote"}, {"id": "e", "component": "hero_number"}]
    locks = look.sequence_locks(shots, {"bar_chart", "doc_quote", "hero_number"})
    assert locks == {"a": "vault", "b": "vault"}
    full = [dict(s, start=i * 5.0, end=(i + 1) * 5.0, move="chart_versus" if s["component"] == "bar_chart" else "doc_pull",
                 kind="graphic") for i, s in enumerate(shots)]
    assign, _ = look.assign_worlds(full, fixed=locks)
    assert assign["a"] == assign["b"] == "vault"


def test_compose_for_picks_world_native_compositions():
    cmp = {"left": {"value": 21.9}, "right": {"value": 11.5}}
    assert look.compose_for("desk", "doc_quote", {"text": "x"}) == "desk_page"
    assert look.compose_for("archive", "comparison", cmp) == "ledger_entries"
    assert look.compose_for("spotlight", "comparison", cmp) == "spot_split"
    assert look.compose_for("archive", "comparison", {}) is None          # nothing to ink
    assert look.compose_for("spotlight", "hero_number", {"value": 5}) == "spot_bleed"
    assert look.compose_for("spotlight", "hero_number", {"text": "AND IF UNITED GOES BANKRUPT"}) == "spot_type"
    assert look.compose_for("archive", "hero_number", {"text": "THE VAULT"}) is None
    assert look.compose_for("desk", "photo_prop", {"src": "photos/x.jpg"}) == "desk_print"
    assert look.compose_for("street", "hero_number", {"value": 5}) is None   # no photo to paint into
    assert look.compose_for("street", "hero_number", {"value": 5}, photo="stills/x.jpg") == "street_paint"
    assert look.compose_for("archive", "hero_number", {"value": 0.01}, dur_s=2.0) == "macro_figure"
    assert look.compose_for("vault", "money_pipe", {}) is None
    plan = {"fps": 30, "beats": [{"id": "a", "kind": "graphic", "duration_frames": 150, "graphic": {"component": "doc_quote", "props": {}}},
                                 {"id": "b", "kind": "graphic", "duration_frames": 150, "graphic": {"component": "money_pipe", "props": {}}}]}
    look.apply_worlds(plan, {"a": look.world_spec("desk"), "b": look.world_spec("vault")})
    assert plan["beats"][0]["world"]["compose"] == "desk_page" and "compose" not in plan["beats"][1]["world"]
    with pytest.raises(ValueError):
        look.world_spec("desk", compose="nope")


def test_world_pressure_never_pays_for_a_weak_picture():
    from types import SimpleNamespace as NS
    P = look.WorldPressure()
    picks = tuple(NS(cand=NS(world="vault"), start=i * 5.0, end=(i + 1) * 5.0) for i in range(12))
    fit = NS(real=True, literal_wrong=False, relevance=0.6, move="footage_full", component=None, kind="video", world=None)
    weak = NS(real=True, literal_wrong=True, relevance=0.6, move="footage_full", component=None, kind="video", world=None)
    low = NS(real=True, literal_wrong=False, relevance=0.05, move="footage_full", component=None, kind="video", world=None)
    coded = NS(real=False, move="doc_pull", component="doc_quote", kind="graphic", world=None)
    for bad in (weak, low):
        assert P.score(picks, bad, 60.0, 65.0) < P.score(picks, coded, 60.0, 65.0)
        assert P.score(picks, bad, 60.0, 65.0) < P.score(picks, fit, 60.0, 65.0)


def test_a_vault_run_is_capped():
    rr = look.world_rules()
    assert look.run_cap("vault", rr) < rr["same_world_run_max_s"]
    assert look.run_cap("desk", rr) < rr["same_world_run_max_s"]      # the Desk is capped too (two documents, then out)


def test_real_picture_budget_gives_way_when_every_real_option_is_weak():
    from types import SimpleNamespace as NS
    from studio.planner.search import Planner
    B = {"real_relevance_floor": 0.22}
    weak = NS(real=True, moving=True, literal_wrong=True, relevance=0.5)
    low = NS(real=True, moving=False, literal_wrong=False, relevance=0.14)
    fit = NS(real=True, moving=False, literal_wrong=False, relevance=0.5)
    coded = NS(real=False, moving=False, literal_wrong=False, relevance=0.8)
    fit.asset, weak.asset, low.asset, coded.asset = "photo:fit", "clip:weak", "photo:low", None
    P = NS(B=B, _yield_cache={}, static=[[weak, low, coded], [weak, fit, coded], [coded]])
    P._fit_real = lambda c: Planner._fit_real(P, c)
    assert Planner._real_yields(P, NS(idx=0)) is True       # only weak pictures: the gap gives way
    assert Planner._real_yields(P, NS(idx=1)) is False      # a fit picture exists: the budget holds
    assert Planner._real_yields(P, NS(idx=2)) is True       # no real picture at all
    assert Planner._real_yields(P, NS(idx=1), True) is True  # the only footage is literal-but-wrong
    assert Planner._real_yields(P, NS(idx=1), False, frozenset({"photo:fit"})) is True   # the fit one is spent
    assert load_rules()["budgets"]["real_relevance_floor"] > 0


def _desk_plan(composes: list[tuple[str, str]], dur: float = 5.0) -> dict:
    """A RenderPlan whose beats carry (world, compose)."""
    return {"fps": 30, "stage": {"chapters": [{"start_frame": 0}]}, "duration_frames": int(len(composes) * dur * 30),
            "beats": [{"id": f"b{i:02d}", "start_frame": int(i * dur * 30), "duration_frames": int(dur * 30),
                       "kind": "graphic", "graphic": {"component": "doc_quote", "props": {}},
                       "world": {"name": w, "compose": c}} for i, (w, c) in enumerate(composes)]}


def test_two_desk_shots_in_a_row_may_not_share_a_composition():
    fill = [("vault", None), ("archive", None), ("street", None), ("map", None)] * 3
    same = _desk_plan(fill[:4] + [("desk", "desk_page"), ("vault", None), ("desk", "desk_page")] + fill)
    found = [f for f in look.lint_world_caps(same) if f.check == "world_composition"]
    assert len(found) == 1 and found[0].severity == "major"
    assert found[0].data["beats"] == ["b04", "b06"] and found[0].data["composition"] == "desk_page"
    rotated = _desk_plan(fill[:4] + [("desk", "desk_page"), ("vault", None), ("desk", "desk_print")] + fill)
    assert not [f for f in look.lint_world_caps(rotated) if f.check == "world_composition"]
    # far apart (more than world_compose_gap_s) is not "in a row"
    far = _desk_plan(fill[:4] + [("desk", "desk_page")] + [("vault", None)] * 14 + [("desk", "desk_page")] + fill)
    assert not [f for f in look.lint_world_caps(far) if f.check == "world_composition"]
    # the plan lint carries it
    from studio.editorial import plan_lint
    assert "world_composition" in {f.check for f in plan_lint.lint(same)[0]}


def test_the_desk_has_its_own_share_run_and_film_caps():
    rr = look.world_rules()
    assert rr["world_share_max_by_world"]["desk"] < rr["world_share_max"]
    assert look.film_cap("desk", rr) <= 0.2 < look.film_cap("vault", rr)
    assert look.run_cap("desk", rr) <= 12
    heavy = _desk_plan([("desk", "desk_page" if i % 2 else "desk_print") for i in range(6)]
                       + [("vault", None), ("archive", None)] * 8)
    checks = {f.check for f in look.lint_world_caps(heavy)}
    assert {"world_film_share", "world_share", "world_run"} <= checks
    # the plan lint polices only the Desk's window caps: a long vault run is the world search's business
    vault = _desk_plan([("vault", None)] * 6 + [("desk", "desk_page"), ("archive", None), ("street", None)] * 4)
    assert not [f for f in look.lint_world_caps(vault) if (f.data or {}).get("world") == "vault"]
    # a plan without worlds has nothing to lint
    bare = _desk_plan([("desk", "desk_page")] * 4)
    for b in bare["beats"]:
        b.pop("world")
    assert look.lint_world_caps(bare) == []


def test_the_world_search_rotates_and_caps_the_desk():
    # a document-heavy cut: every other shot wants the Desk, all as the same page
    shots = []
    for i in range(40):
        m, c = (("doc_pull", "doc_quote") if i % 2 == 0 else ("diagram_full", "money_pipe"))
        shots.append({"id": f"s{i:02d}", "start": i * 5.0, "end": (i + 1) * 5.0, "move": m, "component": c,
                      "kind": "graphic"})
    assign, rep = look.assign_worlds(shots, [(0.0, "one"), (100.0, "two")])
    rr = look.world_rules()
    assert rep["world_share"].get("desk", 0) <= look.film_cap("desk", rr) + 1e-6
    desk = [s for s in look._shots(shots, None) if assign[s.id] == "desk"]
    assert desk, "the Desk is still used"
    for a, b in zip(desk, desk[1:]):
        if b.start - a.end <= look.rotation_rules(rr)[1]:
            assert a.composition_in("desk") != b.composition_in("desk"), (a.id, b.id)
    assert not [v for v in rep["violations"] if "world_composition" in str(v) or "world_film_share" in str(v)]
