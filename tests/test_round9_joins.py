"""Round 9 (ep02 viewer pass): the joins between shots (cut_qc.join_findings), a word said twice in one picture
(geometry_qc text_repeat), and the kit causes the pass found: the quote's bare cut frame, the ticket that printed its
title three times and set its second row under the caption, the lone-city locator, the source slug's size."""
from __future__ import annotations

import json
import re
import shutil
import subprocess
from pathlib import Path

import numpy as np
import pytest

from studio.editorial.cut_qc import JOIN_BLANK_EDGE, join_blank, join_findings, join_frames
from studio.editorial.geometry_qc import frame_findings, sample_frames

ROOT = Path(__file__).resolve().parents[1]
KIT = ROOT / "renderer" / "src" / "kit"
ESBUILD = ROOT / "renderer" / "node_modules" / ".bin" / "esbuild"
needs_node = pytest.mark.skipif(not shutil.which("node") or not ESBUILD.exists(), reason="needs node + esbuild")


def _run(tmp_path, rel: str, expr: str):
    entry = tmp_path / "entry.ts"
    entry.write_text(f"import * as M from {json.dumps(str((KIT / rel).with_suffix('')))};\n"
                     f"console.log(JSON.stringify({expr}));\n")
    out = tmp_path / "e.cjs"
    subprocess.run([str(ESBUILD), str(entry), "--bundle", "--platform=node", "--format=cjs", "--log-level=error",
                    "--loader:.json=json", f"--outfile={out}"], check=True, cwd=ROOT / "renderer")
    return json.loads(subprocess.run(["node", str(out)], check=True, capture_output=True, text=True).stdout)


def beat(bid, start, dur, comp, **kw):
    return {"id": bid, "kind": "graphic", "start_frame": start, "duration_frames": dur,
            "graphic": {"component": comp, "props": {}}, **kw}


def texts(d: dict) -> dict:
    return {"texts": [{"text": k, "role": "graphic", "opacity": 1, "px": (b[3] - b[1]) * 1.2, "box": b, "ink": b}
                      for k, b in d.items()]}


# ep02 u047 > u048 as the probe measured them (ink boxes): the scale diagram cut to itself 1.12x and ~108px over
U047_LAST = {"$250K": [369, 361, 617, 420], "PAID ONCE": [384, 434, 601, 461], "AAIRPASS": [830, 309, 1075, 346],
             "for life": [886, 364, 1021, 416], "PRIME": [878, 546, 999, 570], "19%": [854, 700, 1022, 752],
             "$47K/YR": [132, 752, 560, 830], "A BANK WOULD CHARGE": [113, 853, 580, 877]}
U048_FIRST = {"$250K": [410, 276, 688, 343], "PAID ONCE": [427, 359, 670, 388], "AAIRPASS": [926, 218, 1201, 259],
              "for life": [989, 280, 1141, 338], "PRIME": [980, 484, 1115, 511], "19%": [954, 656, 1141, 714],
              "$47K/YR": [144, 716, 624, 802], "A BANK WOULD CHARGE": [123, 827, 646, 854]}


def _plan(comp_a="spine_diagram", comp_b="spine_diagram", **kb):
    return {"fps": 30, "height": 1080, "beats": [beat("u047", 0, 100, comp_a), beat("u048", 100, 60, comp_b, **kb)]}


def test_a_small_reframe_of_the_same_picture_is_a_jump():
    side = {"frames": {"99": texts(U047_LAST), "100": texts(U048_FIRST)}}
    found = join_findings(_plan(), side)
    assert [f.check for f in found] == ["join_jump"] and found[0].beat == "u048" and found[0].severity == "major"
    assert 1.08 < found[0].data["zoom"] < 1.16 and 80 < found[0].data["move_px"] < 140
    # a carry opens on the outgoing picture by design; another component is another picture
    assert not join_findings(_plan(carry={"source": "figure"}), side)
    assert not join_findings(_plan(comp_b="hero_number"), side)
    # a decisive reframe (2x closer) is a cut, and the very same picture (no move) is not a jump
    close = {k: [960 + 2 * (b[0] - 960), 470 + 2 * (b[1] - 470), 960 + 2 * (b[2] - 960), 470 + 2 * (b[3] - 470)]
             for k, b in U047_LAST.items()}
    assert not join_findings(_plan(), {"frames": {"99": texts(U047_LAST), "100": texts(close)}})
    assert not join_findings(_plan(), {"frames": {"99": texts(U047_LAST), "100": texts(U047_LAST)}})


# salad u022 > u023 (round 10) as the probe measured them: identical cameras; HAUPT is lit (1.3x) on the outgoing
# side and at rest on the incoming one, SUSPENDED does not move
U022_LAST = {"HAUPT": [748.6, 665.6, 1029, 720.6], "SUSPENDED": [641.2, 425.4, 1137.1, 551]}
U023_FIRST = {"HAUPT": [781.3, 664.5, 997.2, 707.9], "SUSPENDED": [641.2, 425.4, 1137.1, 551]}


def test_a_label_changing_size_on_its_own_is_not_a_zoom():
    """The median of two height ratios (1.00, 0.79) read as a 0.89x jump on identical cameras. The zoom is the one
    the most labels agree on (JUMP_RATIO_TOL): a lone label that grows or shrinks is not the camera."""
    side = {"frames": {"99": texts(U022_LAST), "100": texts(U023_FIRST)}}
    assert join_findings(_plan(), side) == []
    # the real jump still reads (all its labels agree on one zoom), and with a lit label added to it
    lit = dict(U048_FIRST, **{"PRIME": [960, 480, 1135, 515]})
    found = join_findings(_plan(), {"frames": {"99": texts(U047_LAST), "100": texts(lit)}})
    assert [f.check for f in found] == ["join_jump"] and 1.08 < found[0].data["zoom"] < 1.16


def test_one_element_jumping_while_the_picture_holds_is_a_pop():
    moved = dict(U047_LAST, **{"19%": [1254, 600, 1422, 652]})   # 19% jumps 400px right, the rest holds
    found = join_findings(_plan(), {"frames": {"99": texts(U047_LAST), "100": texts(moved)}})
    assert [(f.check, f.data.get("text")) for f in found] == [("join_pop", "19%")]


def _ground(text: bool) -> np.ndarray:
    import cv2
    rng = np.random.default_rng(1)
    im = np.full((270, 480, 3), (60, 80, 30), np.uint8)
    im = np.clip(im.astype(int) + rng.normal(0, 1.5, im.shape), 0, 255).astype(np.uint8)
    if text:
        for i, line in enumerate(("We thought originally it would", "be something that firms would", "buy for top employees")):
            cv2.putText(im, line, (60, 90 + 28 * i), cv2.FONT_HERSHEY_SIMPLEX, 0.7, (235, 240, 240), 2, cv2.LINE_AA)
    return im


def test_a_near_blank_frame_at_the_cut_is_a_flash():
    # ep02 u027 > u028: the quote's cut frame measured 0 / 0 (edge / strong ink); the next lowest cut frame 0.0086
    assert JOIN_BLANK_EDGE < 0.0086
    bare, card = _ground(False), _ground(True)
    assert join_blank(bare) and not join_blank(card)
    plan = _plan("hero_number", "quote")
    found = join_findings(plan, None, {99: card, 100: bare})
    assert [(f.check, f.beat) for f in found] == [("join_flash", "u048")]
    assert [(f.check, f.beat) for f in join_findings(plan, None, {99: bare, 100: card})] == [("join_flash", "u047")]
    assert not join_findings(plan, None, {99: bare, 100: bare})      # a designed black / blank on both sides
    assert join_frames(plan) == [99, 100]


def test_the_probe_samples_the_join_and_check_cut_reads_it():
    plan = _plan()
    for b in plan["beats"]:
        b["sync"] = []
    fr = sample_frames(plan)
    assert 99 in fr and 100 in fr
    src = (ROOT / "studio/editorial/cut_qc.py").read_text()
    assert "join_findings(plan, None, grab(video, join_frames(plan)" in src
    assert "join_findings(plan, sidecar)" in (ROOT / "studio/editorial/geometry_qc.py").read_text()


# ---- text_repeat

def test_a_word_set_three_times_on_a_ticket_is_a_repeat_a_stamp_is_one_label():
    b = beat("u003", 0, 160, "macro_insert")
    t = lambda s, px, grp: {"text": s, "role": "graphic", "opacity": 1, "px": px, "grp": grp,  # noqa: E731
                            "box": [800, 400, 900, 450], "ink": [800, 400, 900, 450]}
    found = frame_findings(b, {"texts": [t("TICKET", 83, 1), t("Ticket", 187, 2), t("TICKET", 28, 3)]}, 100, fps=30)
    assert [(f.check, f.severity) for f in found] == [("text_repeat", "minor")]
    stamp = {"texts": [t("CANCELLED", 55, 7), t("CANCELLED", 55, 7), t("CANCELLED", 93, 7),
                       t("CANCELLED", 55, 9), t("CANCELLED", 93, 9)]}   # the sheet drawn twice: two stamps
    assert not frame_findings(b, stamp, 100, fps=30)
    assert not frame_findings(beat("u044", 0, 160, "route_map"), {"texts": [t("Dallas", 82, 1), t("DALLAS", 26, 2)]},
                              100, fps=30)
    assert 'data-label="stamp"' in (KIT / "MacroInsert.tsx").read_text()


# ---- the kit causes

def test_quote_words_and_mark_are_on_the_cut_frame():
    src = (KIT / "Quote.tsx").read_text()
    assert "export const QUOTE_WORD_FLOOR = CUT_FLOOR;" in src
    assert "[QUOTE_WORD_FLOOR, 1]" in src and "0.9 * cutFloor(mark)" in src and "[0.12, 1]" not in src


@needs_node
def test_ticket_fields_clear_the_caption_and_a_bare_ticket_says_its_title_once(tmp_path):
    r = _run(tmp_path, "MacroInsert.tsx", "[M.ticketBlock(1, 260), M.ticketBlock(2, 190), M.ticketBlock(2, 120), M.TICKET_FOOT]")
    one, two, fit, foot = r
    for blk, rows in ((one, 1), (two, 2), (fit, 2)):
        bottom = blk["top"] + rows * (38 + blk["big"]) + 52 * (rows - 1)
        assert bottom <= foot + 0.5, blk
        # the sheet sits at y 130, its left end ~90 lower at -6deg, creeping to 1.09x about y 594: above the caption
        assert 594 + (130 + bottom + 90 - 594) * 1.09 < 880, blk
    assert one["big"] == 260 and 120 <= two["big"] <= 150 and fit["big"] == 120
    src = (KIT / "MacroInsert.tsx").read_text()
    assert src.count("{bare ? null : (") == 2   # the band's and the stub's title, not on a bare ticket


@needs_node
def test_a_lone_place_locator_frames_its_region(tmp_path):
    r = _run(tmp_path, "GeoRouteMap.tsx", "[M.LONE_MIN_SPAN_DEG, M.MAP_MIN_SPAN_DEG, M.ADMIN1_DETAIL]")
    lone, base, admin = r
    assert 8 <= lone <= 10 and lone > base
    assert admin["alpha"] >= 0.35 and admin["width"] >= 1.2
    # the geometry check's locator limit still holds a lone place at its new span (9 degrees ~1000 km)
    from studio.editorial.geometry_qc import LOCATOR_MAX_KM
    assert lone * 111.2 < LOCATOR_MAX_KM
    assert "nodes.length === 1 && !arcs.length ? LONE_MIN_SPAN_DEG" in (KIT / "GeoRouteMap.tsx").read_text()


def test_source_slug_reads_on_a_phone_on_the_desk_paper():
    src = (KIT / "stage" / "parts.tsx").read_text()
    size = int(re.search(r"SOURCE_SLUG = \{left: \d+, bottom: \d+, size: (\d+)\}", src).group(1))
    assert size * 0.96 >= 22   # the Desk lays its paper at ~0.96: the 22px slug drew at 21.2px (ep02 u007)


def test_bleed_figure_foot_clears_the_caption_pill_under_the_push():
    # ep02 u038: a 276px "$233,509.93" on the 846 baseline inked to y 906 at the push's end (pill top ~903): the "$"
    # descender reaches 0.154 of the size under the baseline before the 1.045 push about y 497
    s = (KIT / "worlds" / "compositions.tsx").read_text()
    base = float(re.search(r"SPOT_BLEED_BASELINE = ([0-9.]+)", s).group(1))
    foot = 497 + (base + 0.154 * 276 - 497) * 1.045
    assert foot <= 895, foot


@needs_node
def test_ledger_rule_runs_under_the_figure_descenders(tmp_path):
    r = _run(tmp_path, "MacroInsert.tsx", "[M.ledgerRules(270), M.ledgerRules(120)]")
    for (a, b), size in zip(r, (270, 120)):
        assert a >= 0.22 * size and b - a == 16   # a comma's tail reaches ~0.2 of the size under the line (ep02 u073)
    src = (KIT / "MacroInsert.tsx").read_text()
    assert 'data-qc="terrain">' in src   # the page's printed rules are its ground: the entry is written over them
