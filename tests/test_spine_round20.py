"""Round 20: spot_foci's fade budget counts the drawing's content parts only (a flow fading with its source is not
one), a cut-in is judged as drawn (its orphans and lines from nowhere faded) inside the search, so a framing that
balances is found rather than the wide view, and no cut-in crops what a lit actor stands on."""
from __future__ import annotations

import json
from functools import lru_cache
from pathlib import Path

from studio.planner.inputs import spine_model
from studio.planner.moves import _spine_compiled
from studio.schemas import diagram_layout as L

ROOT = Path(__file__).resolve().parent.parent


@lru_cache(maxsize=1)
def _ep02():
    spec, _ = _spine_compiled(spine_model(json.loads((ROOT / "examples/ep02_aairpass/forever_scale.diagram.json").read_text())))
    return spec


def _spot(spec, key):
    return next(((n, f) for n, f in spec.foci.items() if n.split("|")[0] == key), (None, None))


def _rest(spec, state):
    return L.camera_of(spec, next(s for s in spec.states if s.name == state))[1]


def test_prime_on_s4_cuts_in_on_a_framing_that_holds():
    # ep02 S4: lighting the gauge faded card, interest, key, infinity and, with its source gone, the loop: five out of
    # ten counted against a budget of four, and the framing the search chose leaned once the loop went. The budget now
    # counts content only and the search judges the fades as drawn, so it takes a framing that balances.
    spec = _ep02()
    name, f = _spot(spec, "spotn_prime_s4")
    assert name is not None and f[2] > _rest(spec, "S4")[2] * 1.01, name
    _, gone, hushed = L.spot_parse(name)
    assert "loop" in gone + hushed and "prime" not in gone


def test_the_budget_counts_content_not_lines():
    # S6: six parts fade, one of them the loop (a flow): five content parts of the drawing's rest, within budget
    spec = _ep02()
    name, f = _spot(spec, "spotn_prime_s6")
    assert name is not None and f[2] > _rest(spec, "S6")[2] * 1.01, name
    placed = L.layout(spec, "S6", spot=())
    _, gone, _ = L.spot_parse(name)
    assert any(not placed[i].content for i in gone if i in placed), gone
    kept = L.spot_kept(spec, ("prime",)) & set(placed)
    rest = {i for i, q in placed.items() if i not in kept and not q.faint and q.content}
    assert len(set(gone) & rest) <= L.SPOT_OUT_MAX * len(rest) < len(gone)


def test_a_cut_in_never_crops_what_its_actor_stands_on():
    # ep02 S2 interest+seat1: the push went to $47K/YR, the lit seat whole at the right edge on a cropped pan, the dim
    # gauge the picture (the cut-in it had before round 20). It holds the wide view now.
    spec = _ep02()
    old = [754.6, 739.8, 1.531]
    placed = L.layout(spec, "S2", spot=("interest", "seat1"))
    assert L.spot_host_cut(spec, placed, ("interest", "seat1"), old)
    assert not L.spot_host_cut(spec, placed, ("interest", "seat1"), _rest(spec, "S2"))
    name, f = _spot(spec, "spot_interest+seat1_s2")
    assert name is None or f[2] <= _rest(spec, "S2")[2] * 1.01, (name, f)


def test_a_stand_inside_the_frame_keeps_its_cut_in():
    # S9's ticket scale: the lit seat on its pan, the pan whole, keeps the cut-in it had
    spec = _ep02()
    name, f = _spot(spec, "spot_tcard+tseat_s9")
    assert name is not None and f[2] > _rest(spec, "S9")[2] * 1.01
    placed = L.layout(spec, "S9", spot=("tcard", "tseat"))
    assert not L.spot_host_cut(spec, placed, ("tcard", "tseat"), f)
