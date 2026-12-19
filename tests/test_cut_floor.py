"""The cut floor: every kit component's main content is on its cut frame (labels, nodes, bars or their ghosts, names);
only emphasis animates in from nothing (rings, highlights, the growing part of a bar, the flow along a pipe).

The ep01 viewer pass found charts that opened on an empty frame: a bar chart with no bars, a timeline that was only a
line and dots, a money pipe that was an empty stage, and a portrait with no name. On a phone, that empty cut frame
reads as a blank cut. This test enumerates the registry (renderer/src/kit/index.tsx KIT). It renders each component's
cut frame and its settled frame, and holds every component to the QC's own blank_cut rule
(studio.editorial.cut_qc.blank_cut).

Run `python tests/test_cut_floor.py [renderer_dir]` for the per-component table.
"""
from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
KIT_INDEX = ROOT / "renderer" / "src" / "kit" / "index.tsx"
BROWSER = os.environ.get("REMOTION_BROWSER",
                         "/opt/pw-browsers/chromium_headless_shell-1243/chrome-headless-shell-linux64/chrome-headless-shell")
FPS = 30
BEAT = 90          # frames per sample scene
SETTLED = 0.7      # the settled frame, as the QC samples it
CUT_PLUS = 2       # the frame a viewer first reads (the coordinator's "cut+2")

PEOPLE = [{"src": "demo/archive.jpg", "name": "A. Archive", "role": "Chief executive"},
          {"src": "demo/harbor.jpg", "name": "B. Harbor", "role": "Finance chief"},
          {"src": "demo/desert.jpg", "name": "C. Desert", "role": "Operations"}]

# one sample scene per registered component (the props the planners write)
SAMPLES: dict[str, dict] = {
    "title_card": {"title": "The Airline That Became a Bank", "subtitle": "A demo"},
    "big_number": {"kicker": "Debt maturing", "value": 2.4, "prefix": "$", "suffix": "B", "label": "due within eighteen months"},
    "bar_chart": {"kicker": "The 2008-09 recession", "title": "How far revenue fell", "orientation": "vertical", "count": "pop",
                  "bars": [{"label": "United", "value": -19}, {"label": "MileagePlus", "value": -2, "highlight": True}],
                  "value_suffix": "%", "decimals": 0, "max": 20},
    "line_chart": {"kicker": "Four decades", "title": "Container throughput", "x_labels": ["1980", "1990", "2000", "2010", "2020"],
                   "series": [{"name": "World", "points": [39, 85, 225, 545, 815]}]},
    "timeline": {"kicker": "The debt", "title": "Repaid almost two years early",
                 "events": [{"date": "Jul 2020", "label": "$6.8B closes"}, {"date": "Jul 2024", "label": "term loan prepaid"},
                            {"date": "Jul 7, 2025", "label": "last bonds redeemed"}, {"date": "Jun 2027", "label": "originally due"}],
                 "highlight_index": 2},
    "quote": {"text": "The container made distance almost irrelevant.", "author": "A. Example", "role": "Port historian"},
    "comparison": {"kicker": "Cost to load one ton", "left": {"label": "Loose cargo", "value": 5.86, "prefix": "$"},
                   "right": {"label": "Container", "value": 0.16, "prefix": "$"}, "verdict": "A 97% drop."},
    "map_pins": {"kicker": "Trade lanes", "title": "The arteries of trade",
                 "pins": [{"x": 0.79, "y": 0.43, "label": "Shanghai", "emphasis": True}, {"x": 0.5, "y": 0.34, "label": "Rotterdam"}]},
    "bullet_list": {"kicker": "The options", "title": "Three ways out",
                    "items": [{"text": "Sell the terminal stake"}, {"text": "Merge with a rival"}, {"text": "Ask lenders for time"}]},
    "headline": {"style": "newspaper", "publication": "The Morning Ledger", "date": "Tuesday, March 12, 2024",
                 "headline": "Northwind Freight Warns of Record Losses", "highlight": "Record Losses"},
    "document": {"title": "Quarterly Report (Illustrative Excerpt)", "page_label": "Page 37",
                 "lines": ["Item 1A. Risk Factors (continued)", "Our results depend on spot and contract rates."]},
    "news_card": {"kind": "transcript", "outlet": "Q1 earnings call", "speaker": "Dana Okafor", "role": "Chief Executive",
                  "text": "We are cutting capacity by a fifth before the summer.", "highlight": "cutting capacity by a fifth"},
    "ticker": {"symbol": "NWFT", "name": "Northwind Freight Co.", "price": 18.42, "change": -6.11, "change_pct": -24.9,
               "points": [24.5, 24.9, 23.9, 21.6, 19.6, 18.42]},
    "route_map": {"kicker": "Core network", "title": "Three of five lanes, suspended", "map_src": "demo/mapplate.jpg",
                  "points": [{"x": 0.3, "y": 0.62, "label": "Port Alder"}, {"x": 0.55, "y": 0.42, "label": "Kestrel Bay"},
                             {"x": 0.8, "y": 0.3, "label": "Marlow Point"}],
                  "routes": [{"from": 0, "to": 1}, {"from": 1, "to": 2}]},
    "lower_third": {"title": "Dana Okafor", "subtitle": "Chief Executive"},
    "number_callout": {"value": 41, "suffix": "%", "label": "fall in spot rates in ten weeks", "position": "right"},
    "mechanism": {"kicker": "How it works", "title": "The sweep"},
    "hero_number": {"value": 21.9, "prefix": "$", "suffix": "B", "decimals": 1, "pill": "June 2020", "sub": "what one part was worth"},
    "portrait_frame": {"src": "demo/archive.jpg", "name": "Scott Kirby", "role": "Chief executive, United Airlines",
                       "pills": [{"text": "CEO from May 20, 2020", "tone": "accent"}], "position": "left"},
    "portrait_roster": {"title": "Who runs it", "people": PEOPLE},
    "photo_prop": {"src": "demo/harbor.jpg", "style": "print", "aspect": "landscape", "side": "right", "title": "The harbour",
                   "pill": "1963", "treatment": "bw"},
    "doc_quote": {"text": "Both firms were suspended by the exchange on Nov. 20", "highlight": "were suspended",
                  "source": "The Vanishing Salad Oil"},
    "name_wall": {"names": ["Ira Haupt", "Williston & Beane", "Bunge", "Allied", "American Express", "Continental Grain"],
                  "highlight": "Allied", "label": "Who was owed"},
    "illustration_plate": {"src": "demo/skyline.jpg", "caption": "illustration"},
    "money_pipe": {"state": "S1", "accent": "card", "note": "how one swipe pays"},
    "spine_diagram": None,   # filled from the example spec (see _spine_props)
    "running_ledger": {"title": "What it cost", "rows": [{"label": "Ira Haupt", "value": 38, "prefix": "$", "suffix": "M"},
                                                         {"label": "Williston & Beane", "value": 1.5, "prefix": "$", "suffix": "M"}],
                       "total": {"value": 39.5, "prefix": "$", "suffix": "M", "label": "so far"}},
    "scale_chart": {"title": "$136M and $6M, to scale", "items": [
        {"value": 136.0, "prefix": "$", "suffix": "M", "decimals": 0, "label": "warehouse receipts", "magnitude": 136e6},
        {"value": 6.0, "prefix": "$", "suffix": "M", "decimals": 0, "label": "quantity of oil", "magnitude": 6e6}]},
    "unit_grid": {"total": 7, "count": 1, "headline": "1 in 7", "label": "miles never redeemed", "icon": "mile"},
    "macro_insert": {"kind": "stamp", "word": "FORGED", "line": "Forged receipts were taken from Bayonne to New York",
                     "kicker": "Fridays in Bayonne"},
    "calendar": {"mode": "month", "year": 1963, "month": 11, "day": 20, "label": "Ira Haupt & Co. was suspended"},
    "case_file": {"files": [{"source": "The New York Times, Jan 6, 1964", "tab": "NY Times", "year": "Jan 1964"},
                            {"source": "The New Yorker, Nov 14, 1964", "tab": "New Yorker", "year": "Nov 1964"}],
                  "active": 0, "claim": "The exchange said the brokerages broke its capital rule.", "standing": "PRESS",
                  "kicker": "REPORTED"},
}
# a second sample where one component draws two ways: a geographic route map (real land, airports) is GeoRouteMap
VARIANTS: dict[str, tuple[str, dict]] = {
    "route_map:geo": ("route_map", {"kicker": "The network", "title": "Newark to Chicago",
                                    "hubs": [{"id": "EWR", "label": "Newark"}, {"id": "ORD", "label": "Chicago"}],
                                    "routes": [{"from": "EWR", "to": "ORD"}], "label_mode": "hubs"}),
}
# components the QC itself exempts from blank_cut: an end card may fade in (cut_qc skips title_card)
EXEMPT = {"title_card": "an end card may fade in; cut_qc does not measure it"}


def kit_components() -> list[str]:
    """The registry's keys, in order (renderer/src/kit/index.tsx `export const KIT`)."""
    src = KIT_INDEX.read_text()
    body = src[src.index("export const KIT"):]
    body = body[:body.index("\n};")]
    return re.findall(r"^\s+([a-z_]+):\s*[A-Z]\w*,", body, re.M)


def _spine_props() -> dict:
    from studio.diagrams import Chain
    from studio.schemas.diagram import DiagramSpec
    spec = DiagramSpec.model_validate_json((ROOT / "fixtures/evals/diagram/money_pipe_subset.diagram.json").read_text())
    return Chain(spec).scene(spec.states[0].name)


def _plan(names: list[str]):
    from studio.schemas.channel import ChannelBible
    from studio.schemas.render_plan import RenderBeat, RenderMotion, RenderPlan, RenderTexture
    from studio.schemas.stage import StageStyle
    from studio.stage import render_stage
    bible = ChannelBible.model_validate_json((ROOT / "fixtures/channel_business.json").read_text())
    beats = []
    for i, n in enumerate(names):
        comp, props = VARIANTS[n] if n in VARIANTS else (n, _spine_props() if n == "spine_diagram" else SAMPLES[n])
        beats.append(RenderBeat(id=n.replace(":", "_"), start_frame=i * BEAT, duration_frames=BEAT, kind="graphic",
                                graphic={"component": comp, "props": props}))
    return RenderPlan(schema_version="1.2", video_id="cut_floor", fps=FPS, duration_frames=BEAT * len(names),
                      palette=bible.palette, typography=bible.typography, beats=beats, texture=RenderTexture(),
                      brand=bible.brand, stage=render_stage(StageStyle(), [(0.0, "Cut floor")]), motion=RenderMotion())


def measure(tmp: Path, names: list[str], renderer: Path = ROOT / "renderer") -> dict[str, dict]:
    """{component: {first, next, vs, blank}}: the QC's blank_cut verdict on each sample's cut frame."""
    import cv2

    from studio.editorial.cut_qc import blank_cut, cut_vs_settled, ink_mask, picture_ink
    p = tmp / "plan.json"
    p.write_text(_plan(names).model_dump_json())
    frames = {n: (i * BEAT, i * BEAT + CUT_PLUS, i * BEAT + int(BEAT * SETTLED)) for i, n in enumerate(names)}
    out_dir = tmp / "frames"
    subprocess.run(["node", "stills.mjs", str(p), str(out_dir), "--frames",
                    ",".join(str(f) for fs in frames.values() for f in fs)],
                   cwd=renderer, check=True, capture_output=True, timeout=1800)
    res = {}
    for n, fs in frames.items():
        ims = [cv2.imread(str(out_dir / f"frame-{f:05d}.png")) for f in fs]
        sm = [cv2.resize(im, (640, 360), interpolation=cv2.INTER_AREA) for im in ims]
        ink = [picture_ink(cv2.resize(im, (640, 360))) for im in ims]
        vs = cut_vs_settled(ink_mask(sm[0]).astype(bool), cv2.cvtColor(sm[0], cv2.COLOR_BGR2GRAY),
                            ink_mask(sm[2]).astype(bool), cv2.cvtColor(sm[2], cv2.COLOR_BGR2GRAY))
        found = blank_cut(n, [(0.0, ink[0]), (CUT_PLUS / FPS, ink[1])], ink[2], 0.0, vs)
        res[n] = {"first": round(ink[0] / max(ink[2], 1e-6), 3), "plus2": round(ink[1] / max(ink[2], 1e-6), 3),
                  "vs": vs, "blank": bool(found)}
    shutil.rmtree(out_dir, ignore_errors=True)
    return res


def test_every_registered_component_has_a_cut_floor_sample():
    """A new component joins the registry with a sample here, so the cut-floor render below covers it."""
    kit = kit_components()
    assert len(kit) >= 30, kit
    assert set(kit) == set(SAMPLES), (sorted(set(kit) - set(SAMPLES)), sorted(set(SAMPLES) - set(kit)))
    assert set(EXEMPT) <= set(SAMPLES)


def test_the_cut_floor_is_one_shared_rule():
    common = (ROOT / "renderer/src/kit/common.tsx").read_text()
    assert "export const CUT_FLOOR = 0.55;" in common and "export const cutFloor = " in common
    # at or above the QC's own fix line ("arrive from >= 40% opacity, never from 0")
    assert 0.4 <= float(re.search(r"CUT_FLOOR = ([\d.]+)", common).group(1)) < 1
    for rel in ("BarChart.tsx", "Timeline.tsx", "stage/MoneyPipe.tsx", "stage/PortraitFrame.tsx"):
        assert "cutFloor(" in (ROOT / "renderer/src/kit" / rel).read_text(), rel


@pytest.mark.render
@pytest.mark.skipif(not shutil.which("node") or not Path(BROWSER).exists() or not (ROOT / "renderer/node_modules").exists(),
                    reason="needs node, the renderer's node_modules and headless chromium")
def test_every_component_has_a_cut_floor(tmp_path):
    names = [n for n in kit_components() if n not in EXEMPT] + list(VARIANTS)
    res = measure(tmp_path, names)
    blank = {n: r for n, r in res.items() if r["blank"]}
    assert not blank, f"components that open on an empty cut frame: {json.dumps(blank, indent=1)}"


if __name__ == "__main__":  # the table: python tests/test_cut_floor.py [renderer_dir]
    import tempfile
    rdir = Path(sys.argv[1]) if len(sys.argv) > 1 else ROOT / "renderer"
    with tempfile.TemporaryDirectory() as td:
        r = measure(Path(td), [n for n in kit_components() if n not in EXEMPT] + list(VARIANTS), rdir)
    for n, v in r.items():
        print(f"{n:20s} {'BLANK' if v['blank'] else 'ok   '} cut {v['first']:.2f} +2 {v['plus2']:.2f} vs {v['vs']}")
    print("blank:", sum(v["blank"] for v in r.values()), "of", len(r))


def test_money_pipe_labels_read_on_a_phone_and_keep_title_safe():
    """MoneyPipe labels are >= 24px at 1080p (BUYS MILES, CASH and AWARD SEATS were 20-22px). YOUR CARD and the note
    sit inside the 96px title-safe sides under the beat camera's 4.5% push (they were 31px and 36px from the edge)."""
    src = (ROOT / "renderer/src/kit/stage/MoneyPipe.tsx").read_text()
    assert "export const LBL_MIN = 24;" in src and "fontSize={Math.max(LBL_MIN, size)}" in src
    assert not re.findall(r"size=\{(1\d|2[0-3])\}", src), "a label under 24px"
    assert not re.findall(r"fontSize=\{(1\d|2[0-3])\}", src), "a text under 24px"
    assert "<FramePinned>" in src and "x={1920 - PIPE_SAFE}" in src and "export const PIPE_SAFE = 96;" in src
    card_x = float(re.search(r"card: \{x: (\d+), y:", src).group(1))
    cx, _cy, z = (float(v) for v in re.search(r"machine: \[([\d.]+), ([\d.]+), ([\d.]+)\]", src).groups())
    push = 1.045
    label_left = card_x - 115          # YOUR CARD at 26px, 0.16em tracking: ~230 units wide, centred on the card
    seal_right = 1640 + 92 + 16       # the seal and its UNITED label
    for scale, centre in ((z, cx), (1.0, 960.0)):   # the machine focus and the wide (zoom 1) frame
        def screen(x):
            return 960 + ((960 + (x - centre) * scale) - 960) * push
        assert screen(label_left) >= 96, (scale, screen(label_left))
        assert screen(seal_right) <= 1824, (scale, screen(seal_right))
