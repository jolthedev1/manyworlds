"""darkspace judges a hero card by the size of its figure, not by the share of the frame its glyphs ink.

salad_back u024 ($4), u134 ($60M), u151 ($82M) on the Vault: a big centred figure whose glyphs cover 8-14% of the
picture was flagged "darkspace" major, while the same card on any non-navy ground scored ~100% (the ink rule
measures the ground). A hero card fails when its figure is small; the content box measures that. Its floor (20%)
keeps the ep01 v8 audit's sparse phrase cards flagged (0.11-0.19) and passes $60M/$82M (0.26); the two-glyph $4
card (0.19) stays flagged: the figure is set no bigger than a four-glyph one, which is the card's weakness."""
import numpy as np

from studio.editorial.pixel_qc import Samples, darkspace, occupancy
from studio.editorial.variety import load_rules, shots

R = load_rules()
P = R["pixels"]
NAVY = np.array([0x0E, 0x15, 0x20], np.uint8)


def _plan(beats):
    return {"fps": 30, "beats": beats, "stage": {"base": "#0E1520"}, "duration_frames": 30 * 12}


def _b(bid, start, dur, props):
    return {"id": bid, "start_frame": start * 30, "duration_frames": dur * 30, "kind": "graphic",
            "camera": {"move": "static"}, "graphic": {"component": "hero_number", "props": props}, "sync": [],
            "transition_in": "hard_cut"}


def test_a_big_centred_figure_passes_and_a_small_one_fails():
    plan = _plan([_b("u024", 0, 4, {"value": 4, "prefix": "$"}), _b("small", 4, 4, {"value": 4, "prefix": "$"}),
                  _b("u151", 8, 4, {"value": 82, "prefix": "$", "suffix": "M"})])
    f = np.tile(NAVY, (48, 108, 192, 1))
    cream = (236, 226, 204)
    # u024 as rendered (192x108 samples): a 2-glyph figure ~25 rows tall, glyph strokes only, pill above, line under
    for x0 in (80, 96):
        f[0:16, 22:48, x0:x0 + 4] = cream; f[0:16, 22:26, x0:x0 + 14] = cream; f[0:16, 44:48, x0:x0 + 14] = cream
    f[0:16, 14:17, 92:100] = cream          # pill
    f[0:16, 52:55, 70:122] = cream          # its line
    # the weak card: the same figure at a third of the size, nothing else
    f[16:32, 36:44, 92:94] = cream; f[16:32, 36:38, 92:100] = cream
    # u151: four glyphs, pill and line
    for x0 in (52, 74, 96, 118):            # as rendered: 4 glyphs ~32 rows tall, ~90 columns wide
        f[32:48, 18:50, x0:x0 + 5] = cream; f[32:48, 18:22, x0:x0 + 18] = cream
    f[32:48, 10:13, 92:100] = cream
    f[32:48, 56:59, 66:126] = cream
    smp = Samples(f, 4.0)
    ink, box = occupancy(f, "#0E1520", P)
    assert ink[8] < P["beat_occupancy_min"] and ink[40] < P["beat_occupancy_min"]   # the old rule flagged both
    found = [x for x in darkspace(plan, smp, ink, box, shots(plan), R) if x.beat]
    assert box[8] < 0.2 <= box[40], (box[8], box[40])
    assert [x.beat for x in found] == ["u024", "small"], [(x.beat, x.data) for x in found]
