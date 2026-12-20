"""A spotlight on the resting camera reads as a cut-in, not a recolour: the camera pushes toward the lit actor (the
largest push that cuts nothing, diagram_layout.spot_foci), its name grows, the rest dims (SpineDiagram.tsx)."""
from __future__ import annotations

import json
import re
from pathlib import Path

from studio.planner.inputs import actor_closeups
from studio.schemas import diagram_layout as L
from studio.schemas.diagram import DiagramSpec
from studio.schemas.graphics import validate_props

ROOT = Path(__file__).resolve().parents[1]
TSX = (ROOT / "renderer/src/kit/stage/SpineDiagram.tsx").read_text()
FOREVER = json.loads((ROOT / "examples/ep02_aairpass/forever_scale.diagram.json").read_text())


def small(**kw) -> DiagramSpec:
    """Three named parts in the middle of a wide frame: room to push in."""
    return DiagramSpec.model_validate({"id": "s", "fit": False, "elements": [
        {"id": "a", "kind": "token", "glyph": "brick", "x": 700, "y": 520, "label": "ALPHA"},
        {"id": "b", "kind": "token", "glyph": "brick", "x": 1220, "y": 520, "label": "BETA"},
        {"id": "c", "kind": "token", "glyph": "seat", "x": 960, "y": 700, **kw}],
        "states": [{"name": "S1"}]})


def test_a_cut_in_pushes_toward_the_lit_actor_and_cuts_nothing():
    spec = L.compile_spec(small(label="GAMMA"))
    got = L.spot_foci(spec, "S1", [("a",)])
    f = got[L.spot_key(("a",), "S1")]
    assert f[2] >= 1.2 and f[0] < 960  # a real push, toward ALPHA on the left
    placed = L.layout(spec, "S1", spot=("a",))
    f0 = [r + L.SPOT_FROM * (v - r) for r, v in zip([960, 540, 1], f)]
    assert L._spot_fades(placed, {"a"}, (f0, f)) == (set(), set())  # nothing cut: nothing to fade


def _cut_words(placed, f, skip):
    return [(p.id, w.text) for p in placed.values() if p.id not in skip and not p.faint and L._worded(p)
            for w in p.words if L._cut(L.to_screen(w.box, f)) or (L._seen(L.to_screen(w.box, f)) and L._band_of(L.to_screen(w.box, f)))]


def test_a_cut_in_crops_the_dimmed_rest_but_never_shows_a_cut_word():
    """ep02: the scale fills the frame, so a 20%+ push crops it; dimmed shapes may crop, a word the frame would cut
    fades (the coordinator's "$USPENDED" rule), and the lit actor stays whole 24px inside the frame. (Round 8: the card's
    push, which put the base truss under the caption plate, now holds the wide view; a seat's still pushes. Round 11:
    a push is 1.4x or more, past the jump band; the seat's no longer holds, the interest's does. Round 12: the interest's
    alone faded half the drawing (SPOT_OUT_MAX) and holds the wide view; the interest and a seat still push. Round 20:
    that push left the lit seat at the frame's edge on its cropped pan (spot_host_cut) and holds wide; the interest and
    the key push.)"""
    spec = L.compile_spec(DiagramSpec.model_validate(FOREVER))
    rest = L.camera_of(spec, spec.states[2])[1]
    ids = ("interest", "key")
    (name, f), = L.spot_foci(spec, "S3", [ids]).items()
    key, gone, hushed = L.spot_parse(name)
    assert key == L.spot_key(ids, "S3") and f[2] >= rest[2] * min(L.SPOT_PUSH) - 0.01 and gone
    placed = L.layout(spec, "S3", spot=ids)
    kept = L.spot_kept(spec, ids)
    f0 = [r + L.SPOT_FROM * (v - r) for r, v in zip(rest, f)]
    for cam in (f0, f):
        assert not _cut_words(placed, cam, set(gone) | set(hushed))
        for i in kept & set(placed):
            assert all(L._whole_in(L.to_screen(b, cam), L.SPOT_EDGE_PX)
                       for b in placed[i].shapes + [w.box for w in placed[i].words])


def test_a_seeded_sliced_word_is_faded_with_its_cut_icon():
    """A dimmed doc whose name the frame slices ("EIPTS") goes whole when its icon is cut too; a pipe's cut label goes
    alone (its line may crop)."""
    spec = L.compile_spec(DiagramSpec.model_validate({"id": "s", "fit": False, "elements": [
        {"id": "a", "kind": "token", "glyph": "brick", "x": 960, "y": 540, "label": "ALPHA"},
        {"id": "r", "kind": "token", "glyph": "doc", "x": 230, "y": 300, "label": "RECEIPTS"},
        {"id": "p", "kind": "flow", "from": [0, 700], "to": [560, 700], "label": "CASH"}],
        "states": [{"name": "S1"}]}))
    placed = L.layout(spec, "S1")
    f = [1000, 560, 1.25]
    assert _cut_words(placed, f, set())  # the seeded defect: this push slices words
    gone, hushed = L._spot_fades(placed, {"a"}, (f,))
    assert "r" in gone and "p" in hushed and not _cut_words(placed, f, gone | hushed)


def test_a_lit_actor_too_tall_to_push_grows_its_name_in_place():
    spec = L.compile_spec(DiagramSpec.model_validate({"id": "s", "fit": False, "elements": [
        {"id": "t", "kind": "container", "x": 960, "y": 860, "w": 400, "h": 760, "label": "TANK"},
        {"id": "a", "kind": "token", "glyph": "brick", "x": 400, "y": 540, "label": "ALPHA"}],
        "states": [{"name": "S1"}]}))
    assert L.spot_foci(spec, "S1", [("t",)]) == {L.spot_key(("t",), "S1"): [960.0, 540.0, 1.0]}


def test_a_lit_name_grows_from_its_top():
    spec = L.compile_spec(small(label="GAMMA"))
    plain = next(w for w in L.layout(spec, "S1")["a"].words if w.role == "label")
    big = next(w for w in L.layout(spec, "S1", spot=("a",))["a"].words if w.role == "label")
    assert abs(big.px - plain.px * L.SPOT_NAME_SCALE) < 0.01
    assert abs(big.box[1] - plain.box[1]) < 0.06 * big.px  # same top: it grows down, away from its icon


def test_a_name_with_no_room_to_grow_keeps_its_size_on_the_cut_in():
    spec = L.compile_spec(DiagramSpec.model_validate({"id": "s", "fit": False, "elements": [
        {"id": "a", "kind": "token", "glyph": "brick", "x": 900, "y": 520, "label": "ALPHA"},
        {"id": "n", "kind": "label", "x": 1010, "y": 618, "text": "NOTE"}], "states": [{"name": "S1"}]}))
    got = L.spot_foci(spec, "S1", [("a",)])  # (round 11: NOTE 4px nearer, as the cut-in now pushes 1.4x or more)
    assert list(got) == [L.spot_key(("a",), "S1", grow=False)]


def test_the_planner_spec_carries_the_cut_ins_and_still_validates():
    spec, _, _ = actor_closeups(FOREVER)
    keys = [k for k in spec["foci"] if k.startswith(("spot_", "spotn_"))]
    assert keys and all(re.fullmatch(r"spotn?_[a-z0-9_+]+_s\d+(\|(out|hush)=[a-z0-9_,]+)*(\|grow=[\d.]+,-?[\d.]+,-?[\d.]+)?", k) for k in keys)
    assert any("+" in k for k in keys)  # two actors lit together have theirs
    assert any("|grow=" in k for k in keys)  # a weak actor grows (round 9: the latch in S8)
    validate_props("spine_diagram", {"spec": spec, "state": "S1", "from_state": "S1", "light": ["card"]})


def test_the_renderer_mirrors_the_cut_in():
    assert f"const SPOT_NAME = {L.SPOT_NAME_SCALE};" in TSX and f"const SPOT_FROM = {L.SPOT_FROM};" in TSX
    assert "const SPOT_DIM = 0.35;" in TSX
    assert "`${grow ? 'spot_' : 'spotn_'}${[...ids].sort().join('+')}_${state.toLowerCase()}`" in TSX
    assert "fades('out')" in TSX and "fades('hush')" in TSX and "k.split('|')[0] === base" in TSX
    assert L.spot_parse("spot_a_s1|out=b,c|hush=d") == ("spot_a_s1", ["b", "c"], ["d"])
    assert L.spot_key(("b", "a"), "S3") == "spot_a+b_s3"


def test_a_grown_name_keeps_the_band_gap_over_the_captions_shadow():
    """salad u117: on the cut-in, the lit CUSTOMERS (x1.3) ended 30px above the caption plate's box but ~10px above
    its shadow. A lit name must keep BAND_GAP_PX above the caption as seen, at every frame of the drift."""
    cap = L.BANDS["caption"]
    seeded = (800.0, 820.0, 1200.0, cap[1] - 30)  # where the grown name sat
    assert not L._band_of(seeded)  # the plate's box alone let it pass
    assert not L._whole_in(seeded, L.SPOT_EDGE_PX)
    assert L._whole_in((800.0, 780.0, 1200.0, cap[1] - L.CAPTION_SHADOW_PX - L.BAND_GAP_PX), L.SPOT_EDGE_PX)


def _caption_gap_ok(raw):
    spec = L.compile_spec(DiagramSpec.model_validate(raw))
    raw2, _, _ = actor_closeups(raw)
    bad, n = [], 0
    for name, f in raw2["foci"].items():
        if not name.startswith(("spot_", "spotn_")):
            continue
        key, _, _ = L.spot_parse(name)
        ids = tuple(key.split("_", 1)[1].rsplit("_", 1)[0].split("+"))
        state = key.rsplit("_", 1)[1].upper()
        st = next(s for s in spec.states if s.name == state)
        rest = L.camera_of(spec, st)[1]
        if f[2] <= rest[2] * 1.01:
            continue
        n += 1
        placed = L.layout(spec, state, probe_tags={i: L.tag_name(i) for i in ids},
                          spot=ids if key.startswith("spot_") else ())
        f0 = [r + L.SPOT_FROM * (v - r) for r, v in zip(rest, f)]
        for k in (0.0, 0.5, 1.0):
            cam = [a + k * (b - a) for a, b in zip(f0, f)]
            for i in L.spot_kept(spec, ids) & set(placed):
                if any(not L._whole_in(L.to_screen(b, cam), L.SPOT_EDGE_PX)
                       for b in placed[i].shapes + [w.box for w in placed[i].words]):
                    bad.append((name, i, k))
    return n, bad


def test_every_ep02_cut_in_keeps_its_lit_parts_clear_of_the_captions():
    n, bad = _caption_gap_ok(FOREVER)
    assert n > 50 and not bad, bad[:5]
