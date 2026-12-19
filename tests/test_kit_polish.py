"""Renderer kit fixes from the salad_back still review (wave 2).

- Hero cards: a short figure ("$4", u024) fills the card up to the height it has, not a flat 400 px cap; the cut frame
  shows the card (was an empty field on u024, u134, u151); a roll never shows a false figure (was $73M for $82M on
  the cut): it pops when the number is said at the cut, and otherwise spins blurred wheels that lock on the true
  digits.
- The Spotlight bleed figure keeps every glyph in frame (the "$" of $40M / $8M was cut at x=-86).
- The desk's rubber stamp keeps its ring legend off the band word ("NE ITEM" under RECEIVED, the D in the ring).
- Chart titles reveal by whole words, never glyphs rising out of a clip ("$39M of rec...", "New York").
- The chapter tag draws no empty box and stays off the end card; maps and scale charts are on the cut frame.

Exported timing and geometry functions run through the renderer's esbuild; the rest reads the source.
"""
import json
import math
import re
import shutil
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
KIT = ROOT / "renderer/src/kit"
ESBUILD = ROOT / "renderer/node_modules/.bin/esbuild"

needs_node = pytest.mark.skipif(not shutil.which("node") or not ESBUILD.exists(),
                                reason="needs node and the renderer's node_modules")


def _run(tmp_path, rel: str, expr: str):
    entry = tmp_path / "entry.ts"
    entry.write_text(f"import * as M from {json.dumps(str((KIT / rel).with_suffix('')))};\n"
                     f"console.log(JSON.stringify({expr}));\n")
    out = tmp_path / "e.cjs"
    subprocess.run([str(ESBUILD), str(entry), "--bundle", "--platform=node", "--format=cjs", "--log-level=error",
                    f"--outfile={out}"], check=True, cwd=ROOT / "renderer")
    return json.loads(subprocess.run(["node", str(out)], check=True, capture_output=True, text=True).stdout)


def _src(rel: str) -> str:
    return (KIT / rel).read_text()


@needs_node
def test_short_hero_figure_fills_the_height_it_has(tmp_path):
    r = _run(tmp_path, "stage/HeroNumber.tsx",
             "[M.HERO_FILL, M.heroFigureMax({pill: true, sub: true, captionSafe: true}), "
             "M.heroFigureMax({pill: false, sub: false, captionSafe: false})]")
    fill, full, bare = r
    assert full > fill["maxFigure"] * 1.15          # "$4" is set bigger than a 4-glyph figure's cap
    # the figure, its pill and sub-line stay between the top safe edge and the caption band
    assert full * (1 + 0.16 + 0.12) + 46 + 64 <= 1080 - 220 - 2 * 64 + 1
    assert bare <= 1080 - 60 - 2 * 64
    s = _src("stage/HeroNumber.tsx")
    assert "heroFigureMax({pill: !!props.pill" in s


@needs_node
def test_roll_never_shows_a_false_figure(tmp_path):
    texts = ["$82M", "$60M", "$1,250.5B", "$4"]
    r = _run(tmp_path, "stage/HeroNumber.tsx",
             f"{json.dumps(texts)}.map((t) => Array.from({{length: 50}}, (_, f) => M.rollWheels(t, f, 40)))")
    for text, frames in zip(texts, r):
        for f, wheels in enumerate(frames):
            assert len(wheels) == len(text)              # the width never changes
            for ch, w in zip(text, wheels):
                if not w["spinning"]:
                    assert w["ch"] == ch, (text, f)      # anything sharp on screen is the true glyph
                else:
                    assert ch.isdigit()                  # only digits spin; "$", ",", ".", "M" stay put
            if f >= 40:
                assert "".join(w["ch"] for w in wheels) == text and not any(w["spinning"] for w in wheels)
        assert any(w["spinning"] for w in frames[0])          # a roll starts spinning, never on a figure
    s = _src("stage/HeroNumber.tsx")
    # a number said within the first frames pops the true figure; the old value count is gone
    assert "land < ROLL_MIN_FRAMES" in s and "from + (value - from)" not in s
    assert int(re.search(r"ROLL_MIN_FRAMES = (\d+)", s).group(1)) >= 12
    assert float(re.search(r"ROLL_BLUR = ([0-9.]+)", s).group(1)) >= 0.15


def test_hero_card_is_on_the_cut_frame():
    s = _src("stage/HeroNumber.tsx")
    assert float(re.search(r"HERO_CUT_FLOOR = ([0-9.]+)", s).group(1)) >= 0.4
    assert "const wait = HERO_CUT_FLOOR" in s
    assert "[HERO_CUT_FLOOR, 1]" in s and "Math.max(HERO_CUT_FLOOR, useLand(0, 10))" in s


def test_bleed_figure_keeps_every_glyph_in_frame():
    s = _src("worlds/compositions.tsx")
    body = s[s.index("export const SpotBleed"):s.index("export const SpotSplit")]
    margin = int(re.search(r"SPOT_BLEED_MARGIN = (\d+)", s).group(1))
    assert margin >= 40
    assert "-0.05 * size" not in body and "st.display, 1980" not in body
    assert "1920 - 2 * SPOT_BLEED_MARGIN" in body and "gutter * u" in body
    # the gutter is never under the margin (round 10: a narrower figure is centred, spotBleedGutter)
    assert "Math.max(SPOT_BLEED_MARGIN, (1920 - figureWidth) / 2)" in s
    # the drift runs inward, away from the edge the figure hugs
    assert "[0, right ? -30 : 30]" in body


@needs_node
def test_desk_stamp_keeps_its_legend_off_the_band(tmp_path):
    r = _run(tmp_path, "worlds/grounds.tsx",
             "[['RECEIVED', 'LINE ITEM · RECEIVED · FROM THE RECORD · '], ['EXHIBIT', 'LINE ITEM · FROM THE RECORD · '], "
             "['FILED', 'LINE ITEM · RECEIVED · FROM THE RECORD · '], ['COPY', 'COPY']]"
             ".map(([w, ring]) => [w, M.stampLayout(w), M.ringHalves(ring, w)])")
    for word, g, (top, bottom) in r:
        b0, b1 = g["band"]
        half = b1 - 100
        assert g["wordLen"] / 2 <= math.sqrt(90 ** 2 - half ** 2), word
        for r_base, inward in ((72, False), (84, True)):
            y_end = r_base * math.sin(math.radians(g["clear"]))
            assert (y_end - 14 if inward else y_end) >= half, (word, r_base)
        assert top and bottom
        if word != "COPY":
            assert word not in top.split(" · ") and word not in bottom.split(" · ")  # the band already says it
    assert r[0][2] == ["LINE ITEM", "FROM THE RECORD"]
    s = _src("worlds/grounds.tsx")
    body = s[s.index("export const Stamp"):s.index("export const Highlighter")]
    assert "mask={`url(#${id}m)`}" in body and "textLength={452}" not in body


def test_chart_titles_reveal_by_whole_words():
    c = (KIT / "common.tsx").read_text()
    body = c[c.index("export const WordReveal"):c.index("export const WordReveal") + 2500]
    assert "overflow: 'hidden'" not in body and "105}%" not in body
    assert float(re.search(r"WORD_CUT_FLOOR = ([0-9.]+)", c).group(1)) >= 0.4
    assert "WordReveal text={title} delay={0} stagger={1} quick" in _src("Header.tsx")


def test_chapter_tag_has_no_empty_box_and_stays_off_the_end_card():
    s = _src("stage/Stage.tsx")
    body = s[s.index("export const ChapterTag"):s.index("export const StageBug")]
    assert "if (!n && !text) return null" in body and "{text ? (" in body
    c = _src("stage/Chrome.tsx")
    assert "const showTag = ch && !endCard" in c and "endRun(beats).has(beat.id)" in c


@needs_node
def test_end_run_is_the_outro_and_the_closing_card(tmp_path):
    beats = ("[{id: 'u154', start_frame: 0, duration_frames: 10, kind: 'graphic', graphic: {component: 'scale_chart'}},"
             " {id: 'u155', start_frame: 10, duration_frames: 10, kind: 'graphic', graphic: {component: 'hero_number'}},"
             " {id: 'end', start_frame: 20, duration_frames: 10, kind: 'graphic', graphic: {component: 'title_card'}}]")
    r = _run(tmp_path, "stage/Chrome.tsx", f"[[...M.endRun({beats})], [...M.endRun({beats}.slice(0, 2))]]")
    assert sorted(r[0]) == ["end", "u155"]      # no tag on the closing card nor on the outro (salad_back u155)
    assert r[1] == ["u155"]                     # no outro: only the last beat


def test_end_card_title_is_on_the_cut_frame():
    assert "<WordReveal text={title} delay={0} stagger={2} quick />" in _src("TitleCard.tsx")


def test_maps_and_scale_charts_are_on_the_cut_frame():
    g = _src("GeoRouteMap.tsx")
    assert float(re.search(r"MAP_CUT_FLOOR = ([0-9.]+)", g).group(1)) >= 0.4
    assert "[MAP_CUT_FLOOR, 1]" in g
    assert "MAP_CUT_FLOOR + (1 - MAP_CUT_FLOOR)" in _src("RouteMap.tsx")
    n = _src("stage/NumberMoves.tsx")
    assert float(re.search(r"SCALE_CUT_FLOOR = ([0-9.]+)", n).group(1)) >= 0.4
    assert "opacity={SCALE_CUT_FLOOR + (1 - SCALE_CUT_FLOOR)" in n


@needs_node
def test_bleed_entrance_never_drops_below_its_settled_line(tmp_path):
    r = _run(tmp_path, "worlds/compositions.tsx", "[-0.5, 0, 0.3, 0.9, 1, 1.15, 1.4].map((k) => M.spotBleedScale(k))")
    assert all(0.85 <= x <= 1 for x in r) and r[-1] == 1      # a spring overshoot never scales past 1
    body = _src("worlds/compositions.tsx")
    body = body[body.index("export const SpotBleed"):body.index("export const SpotSplit")]
    # the entrance scales about the baseline corner; it never translates down (the old 120px rise through captions)
    assert "(1 - k) * 120" not in body and "${0.98 * size * u}px`" in body and "scale(${spotBleedScale(k)})" in body


@needs_node
def test_world_pan_is_short_and_front_loaded(tmp_path):
    plan = ("{width: 1920, height: 1080, fps: 30, sequences: [{id: 's', beats: ['a', 'b'], pan_frames: 22}], beats: ["
            "{id: 'a', kind: 'graphic', start_frame: 0, duration_frames: 108, graphic: {component: 'photo_prop'}},"
            "{id: 'b', kind: 'graphic', start_frame: 108, duration_frames: 149, graphic: {component: 'photo_prop'}}]}")
    r = _run(tmp_path, "../motion/world.ts",
             f"(() => {{ const p = {plan}; const w = M.resolveWorlds(p, p.beats).get('b').group;"
             "return {pan: w.pan[1], e2: M.PAN_EASE(2 / 14), e4: M.PAN_EASE(4 / 14),"
             " x: [0, 1, 2, 3, 4, 8].map((f) => M.camAt(w, 108 + f).x)}; })()")
    assert r["pan"] <= 16                        # a plan's 22-frame pan is shortened
    assert r["e2"] >= 0.4 and r["e4"] >= 0.7     # was 0.01 and 0.04: the old print held into the next line
    # by the cut's third frame the camera is over a third of the way to the new scene (was 1%)
    assert r["x"][2] - r["x"][0] >= 0.35 * 1920
    assert all(b >= a for a, b in zip(r["x"], r["x"][1:]))


@needs_node
def test_a_card_that_names_its_chapter_shows_it_once(tmp_path):
    r = _run(tmp_path, "stage/Chrome.tsx",
             "[[{kicker: 'Q2'}, 'Q2'], [{pill: 'q 5'}, 'Q5'], [{kicker: 'The Fund'}, 'Q2'], [{}, 'Q2'], [{pill: 'Q2'}, '']]"
             ".map(([p, l]) => M.cardNamesChapter(p, l))")
    assert r == [True, True, False, False, False]
    assert "!namesChapter" in _src("stage/Chrome.tsx")   # the chrome tag stands down (salad_back u015, u106, u132)


@needs_node
def test_a_firm_name_is_never_split_around_its_ampersand(tmp_path):
    # salad timeline: a balanced wrap set "Ira Haupt & / Co."
    g, one, glued = _run(tmp_path, "common.tsx",
                         "[M.glueName('Ira Haupt & Co. suspended'), M.estLines('Ira Haupt & Co.', 40, 2000), "
                         "M.estLines(M.glueName('Ira Haupt & Co. and Williston & Beane'), 40, 330)]")
    assert g == "Ira Haupt\u00a0&\u00a0Co. suspended"
    assert one == 1 and glued >= 2
    assert "{glueName(e.label)}" in _src("Timeline.tsx") and "linesOf(glueName(e.label)" in _src("Timeline.tsx")
