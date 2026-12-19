"""geometry_qc's label_run and covered_part checks, and the Money Pipe layout they found at fault (round 8):
neighbouring exit words read as one phrase ("DEVALUE MOVE MONEY"), DEFAULT ran into the lock beside it, the gauge
callout cut the 2c coin, and the ownership wire ran in the frame's margin."""
from __future__ import annotations

import re
from pathlib import Path

from studio.editorial.geometry_qc import covered_part_findings, frame_findings, label_run_findings
from studio.planner.framing import PIPE_BOXES, SAFE, clash, in_margin, pipe_cam, to_screen, visible

ROOT = Path(__file__).resolve().parents[1]
PIPE = (ROOT / "renderer/src/kit/stage/MoneyPipe.tsx").read_text()
BEAT = {"id": "u094", "kind": "graphic", "start_frame": 0, "duration_frames": 150,
        "graphic": {"component": "money_pipe", "props": {"state": "S8"}}}


def text(s, box, px=25, name="text#remotion-canvas", **kw):
    return {"text": s, "role": "graphic", "name": name, "px": px, "opacity": 1, "box": box, **kw}


def runs(geo):
    return label_run_findings(BEAT, geo, 120, fps=30)


# ---- label_run

def test_two_words_6px_apart_on_one_baseline_are_flagged():
    # today's render: DEVALUE ends at 678, MOVE MONEY starts at 684, both 25px tracked caps on the 164 baseline
    geo = {"texts": [text("DEVALUE", [540, 146, 678, 164]), text("MOVE MONEY", [684, 146, 894, 164])]}
    found = runs(geo)
    assert [f.check for f in found] == ["label_run"] and found[0].severity == "major"
    assert "DEVALUE" in found[0].detail and "MOVE MONEY" in found[0].detail
    # it is wired into the settled frame's checks, not the mid-build ones
    assert any(f.check == "label_run" for f in frame_findings(BEAT, geo, 120, fps=30, settled=True))
    assert not any(f.check == "label_run" for f in frame_findings(BEAT, geo, 120, fps=30, settled=False))


def test_a_clear_gap_another_line_or_one_label_split_in_two_is_not_flagged():
    a = text("DEVALUE", [451, 146, 589, 164])
    assert not runs({"texts": [a, text("MOVE MONEY", [645, 146, 855, 164])]})                # 56px = 2.2 em
    assert not runs({"texts": [a, text("FLIGHTS", [600, 107, 736, 141])]})                   # 23px higher
    assert runs({"texts": [a, text("MOVE MONEY", [592, 146, 802, 164])]})                    # 3px: touching
    assert not runs({"texts": [{**a, "grp": 4}, text("MOVE MONEY", [600, 146, 810, 164], grp=4)]})  # one line set
    assert not runs({"texts": [text("\u201c", [380, 120, 440, 170], px=60), a]})              # a hanging quote mark
    same = "tspan@exit-word#remotion-canvas"
    assert not runs({"texts": [text("DEVALUE", [451, 146, 589, 164], name=same),
                               text("MOVE MONEY", [600, 146, 810, 164], name=same)]})       # one label, one slot
    faint = text("MOVE MONEY", [600, 146, 810, 164], opacity=0.1)
    assert not runs({"texts": [a, faint]})
    cap = {**text("MOVE MONEY", [600, 146, 810, 164]), "role": "caption"}
    assert not runs({"texts": [a, cap]})


# ---- covered_part

def test_a_part_partly_under_a_callout_is_flagged_whole_or_clear_is_not():
    def geo(cov):
        return {"parts": [{"part": "coin2", "box": [770, 292, 830, 352],
                           "covered": {"cov": cov, "by": "reservoir", "cbox": [801, 325, 1119, 443]}}]}
    found = covered_part_findings(BEAT, geo(0.22), 120, fps=30)      # today's render: the gauge over the 2c coin
    assert [f.check for f in found] == ["covered_part"] and "coin2" in found[0].detail and found[0].severity == "major"
    assert not covered_part_findings(BEAT, geo(0.05), 120, fps=30)  # a graze
    assert not covered_part_findings(BEAT, geo(1.0), 120, fps=30)   # hidden whole: reads as gone, not cut
    assert not covered_part_findings(BEAT, {"parts": [{"part": "coin2", "box": [0, 0, 1, 1]}]}, 120, fps=30)


def test_the_probe_collects_parts_and_callouts():
    js = (ROOT / "renderer/geometry_qc.mjs").read_text()
    assert "[data-part]" in js and "[data-callout]" in js and "parts" in js


# ---- the Money Pipe layout

LBL_EM = 0.84   # tracked caps (0.16em) of the label face: ~0.8 em a character as rendered (DEVALUE 138px at 25px)
WORDS = ["DEVALUE", "MOVE MONEY", "SHUT DOWN", "BANKRUPTCY"]


def exits_x():
    m = re.search(r"exits: \[(\{x.*?)\],", PIPE)
    return [int(v) for v in re.findall(r"x: (\d+)", m.group(1))]


def test_exit_words_stand_at_least_1_5_em_apart():
    xs = exits_x()
    size = 25
    spans = [(x - len(w) * LBL_EM * size / 2, x + len(w) * LBL_EM * size / 2) for x, w in zip(xs, WORDS)]
    for (a0, a1), (b0, b1) in zip(spans, spans[1:]):
        assert b0 - a1 >= 1.5 * size, (spans,)


def test_default_clears_its_post_and_the_next_door():
    xs = exits_x()
    m = re.search(r"<Lbl c=\{c\} x=\{x \+ (\d+)\} y=\{y \+ 18\} t=\{c\.L\('thread'\)\} size=\{24\}", PIPE)
    off = int(m.group(1))
    assert off - (40 + 5) >= 0.6 * 24           # the post's dot (x + 40, r 5) clear of the D
    end = xs[2] + off + len("DEFAULT") * 1.2 * 24  # DEFAULT is wide caps: ~1.2 em a letter (202px at 24px)
    assert (xs[3] - 22) - end >= 1.5 * 24        # and of exit 3's door
    assert "i === 2 ? sh.thread" in PIPE


def test_the_coins_hide_under_the_gauge_and_daily_stands_off_the_2c_coin():
    assert re.search(r'id="coin2"', PIPE) and re.search(r'id="coin1"', PIPE)
    for coin in ("coin2", "coin1"):
        line = next(ln for ln in PIPE.splitlines() if f'id="{coin}"' in ln and "<Coin" in ln)
        assert "(1 - sh.gauge)" in line, line
    cx = int(re.search(r"coin2: \{x: (\d+)", PIPE).group(1))
    vx = int(re.search(r"valve: \{x: (\d+)", PIPE).group(1))
    dx = int(re.search(r"translate\(\$\{x - (\d+)\} \$\{y - 70\}\)", PIPE).group(1))
    daily_right = vx - dx + 60   # DAILY (30px, 0.08em tracking, rotated -6deg) ends ~60 right of the stamp centre
    assert (cx - 14) - daily_right >= 1.5 * 28       # the 2c glyphs (28px) start ~14 left of the coin centre
    assert PIPE_BOXES["coin2"][0] == cx - 30


def test_the_ownership_wire_runs_inside_title_safe_and_framing_keeps_it_there():
    m = re.search(r"const OWN_PATH = `[^`]*L(\d+) 640 L(\d+) ", PIPE)
    x = int(m.group(1))
    assert x == int(m.group(2)) and x + 12 == PIPE_BOXES["ownership"][2]
    assert x <= SAFE[2] - 40                     # at zoom 1, with the beat push, still inside 1824
    # a connector side edge in the frame's margin is a clash; cut by the frame or wholly inside is fine
    assert in_margin((1000, 0, 1898, 10)) and not in_margin((1000, 0, 1990, 10)) and not in_margin((1000, 0, 1800, 10))
    for st in ("S4", "S5", "S6", "S8", "S9"):
        for focus in (None, "all", "machine", "seal", "ledger", "box", "dial"):
            cam = pipe_cam({"state": st, "focus": focus})
            vis = visible(st)
            assert not clash(cam, vis), (st, focus, cam)
            if "ownership" in vis:
                wx = to_screen((x, 0, x, 0), cam)[0]
                assert not (SAFE[2] < wx <= 1920), (st, focus, cam, wx)


def test_a_word_drawn_twice_in_place_and_designed_rows_are_one_label():
    # MacroInsert draws its figure twice in place (two layers): "8" of one copy and "0" of the other are not a run
    eight, zero = text("8", [300, 370, 520, 665], px=270, grp=1), text("0", [590, 357, 800, 652], px=270, grp=1)
    assert not runs({"texts": [eight, zero, {**eight, "grp": 3}, {**zero, "grp": 3}]})
    # the calendar's weekday heads (month page) and week strip are one [data-label] row each
    cal = (ROOT / "renderer/src/kit/stage/CalendarPage.tsx").read_text()
    assert '<g data-label="weekdays">' in cal and '<g data-label="week">' in cal
    js = (ROOT / "renderer/geometry_qc.mjs").read_text()
    assert "closest('[data-label]')" in js and "grp: grpOf(el)" in js
