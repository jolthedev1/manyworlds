"""Write public/demo/demo-plan.json: a ~37 s RenderPlan exercising every beat kind,
kit component, transition and overlay, plus burned-in captions and a music bed.

Usage: python3 scripts/make_demo_plan.py   (also writes the v1.1 demo plans; see main_v11)
"""

from __future__ import annotations

import json
from pathlib import Path

OUT = Path(__file__).resolve().parent.parent / "public" / "demo" / "demo-plan.json"
FPS = 30

beats_spec = [
    # (id, frames, transition, kind, extra)
    ("b01", 78, "hard_cut", "graphic", {"graphic": {"component": "title_card", "props": {
        "kicker": "Chapter One",
        "title": "The Box That Shrank the World",
        "subtitle": "How a steel container rewired global trade",
    }}}),
    ("b02", 66, "crossfade", "image", {
        "src": "demo/harbor.jpg",
        "camera": {"move": "push_in", "start_scale": 1.0, "end_scale": 1.14, "ease": "easeInOut"},
        "overlay": {"kind": "date_stamp", "text": "1956", "subtext": "Port Newark, New Jersey"},
        "credit": "Illustration: demo asset (procedural)",
    }),
    ("b03", 78, "whip", "graphic", {"graphic": {"component": "big_number", "props": {
        "kicker": "Seaborne trade",
        "value": 80, "suffix": "%",
        "label": "of world trade by volume travels by sea",
        "context": "Most of it, by value, inside a standard steel box.",
        "source": "Source: UNCTAD Review of Maritime Transport (illustrative)",
    }}}),
    ("b04", 66, "dip_to_black", "image", {
        "src": "demo/skyline.jpg",
        "camera": {"move": "pan_right", "start_scale": 1.15, "end_scale": 1.15, "ease": "easeInOut"},
        "overlay": {"kind": "lower_third", "text": "Malcom McLean", "subtext": "Trucking entrepreneur"},
    }),
    ("b05", 96, "crossfade", "graphic", {"graphic": {"component": "bar_chart", "props": {
        "kicker": "Throughput, 2023",
        "title": "The world's busiest container ports",
        "subtitle": "Million twenty-foot equivalent units (TEU)",
        "bars": [
            {"label": "Shanghai", "value": 49.2, "highlight": True},
            {"label": "Singapore", "value": 39.0},
            {"label": "Ningbo-Zhoushan", "value": 35.3},
            {"label": "Shenzhen", "value": 29.9},
            {"label": "Qingdao", "value": 28.8},
            {"label": "Rotterdam", "value": 13.4},
        ],
        "decimals": 1,
        "source": "Source: port authorities (illustrative figures)",
    }}}),
    ("b06", 57, "hard_cut", "video", {
        "src": "demo/harbor-drift.mp4",
        "camera": {"move": "parallax", "start_scale": 1.0, "end_scale": 1.0},
        "overlay": {"kind": "location", "text": "Rotterdam", "subtext": "51.92° N  4.48° E"},
    }),
    ("b07", 111, "whip", "graphic", {"graphic": {"component": "line_chart", "props": {
        "kicker": "Four decades of growth",
        "title": "Global container throughput",
        "subtitle": "Million TEU handled per year",
        "x_labels": ["1980", "1985", "1990", "1995", "2000", "2005", "2010", "2015", "2020", "2023"],
        "series": [
            {"name": "World", "points": [39, 57, 85, 137, 225, 377, 545, 680, 815, 866]},
            {"name": "Europe", "points": [15, 20, 28, 40, 58, 82, 98, 108, 112, 114]},
        ],
        "annotations": [{"index": 5.7, "label": "2009 crash"}],
        "source": "Source: illustrative series for demo",
    }}}),
    ("b08", 57, "crossfade", "image", {
        "src": "demo/desert.jpg",
        "camera": {"move": "pull_out", "start_scale": 1.18, "end_scale": 1.0, "ease": "easeOut"},
        "overlay": {"kind": "stat", "text": "$14T", "subtext": "goods shipped by container each year (illustrative)"},
    }),
    ("b09", 111, "hard_cut", "graphic", {"graphic": {"component": "timeline", "props": {
        "kicker": "The rise of the box",
        "title": "From one ship to a global system",
        "events": [
            {"date": "1956", "label": "Ideal X sails", "detail": "58 containers, Newark to Houston"},
            {"date": "1966", "label": "First transatlantic service"},
            {"date": "1968", "label": "ISO size standard", "detail": "20 ft and 40 ft boxes"},
            {"date": "1984", "label": "Double-stack rail"},
            {"date": "2006", "label": "Emma Maersk", "detail": "~15,000 TEU"},
            {"date": "2021", "label": "Ever Given blocks Suez"},
        ],
    }}}),
    ("b10", 84, "dip_to_black", "graphic", {"graphic": {"component": "quote", "props": {
        "text": "The container didn't just make shipping cheaper. It made distance almost irrelevant.",
        "author": "A. Example",
        "role": "Port historian (demo quote)",
        "year": 2019,
    }}}),
    ("b11", 93, "crossfade", "graphic", {"graphic": {"component": "comparison", "props": {
        "kicker": "Cost to load one ton, 1956",
        "left": {"label": "Loose cargo", "value": 5.86, "prefix": "$", "caption": "Break-bulk, loaded by hand"},
        "right": {"label": "Container", "value": 0.16, "prefix": "$", "caption": "Ideal X's first voyage"},
        "verdict": "A 97% drop, overnight.",
    }}}),
    ("b12", 57, "whip", "image", {
        "src": "demo/archive.jpg",
        "camera": {"move": "pan_left", "start_scale": 1.12, "end_scale": 1.12, "ease": "linear"},
        "overlay": {"kind": "source_credit", "text": "Source: demo archive", "subtext": "procedural texture"},
        "credit": "Document: illustrative",
    }),
    ("b13", 114, "crossfade", "graphic", {"graphic": {"component": "map_pins", "props": {
        "kicker": "Trade lanes",
        "title": "The arteries of global trade",
        "pins": [
            {"x": 0.79, "y": 0.43, "label": "Shanghai", "sublabel": "49.2M TEU", "emphasis": True},
            {"x": 0.72, "y": 0.64, "label": "Singapore", "sublabel": "39.0M TEU"},
            {"x": 0.50, "y": 0.34, "label": "Rotterdam", "sublabel": "13.4M TEU", "label_side": "top"},
            {"x": 0.15, "y": 0.47, "label": "Los Angeles", "sublabel": "8.6M TEU"},
            {"x": 0.28, "y": 0.40, "label": "New York", "sublabel": "7.8M TEU"},
            {"x": 0.60, "y": 0.52, "label": "Jebel Ali", "sublabel": "14.5M TEU", "label_side": "bottom"},
        ],
        "arcs": [
            {"from": 0, "to": 3},
            {"from": 1, "to": 2},
            {"from": 0, "to": 1, "tone": "accent_2"},
            {"from": 2, "to": 4, "tone": "accent_2"},
        ],
        "region_label": "Schematic · not to scale",
    }}}),
    ("b14", 102, "hard_cut", "graphic", {"graphic": {"component": "bullet_list", "props": {
        "kicker": "Why the box won",
        "title": "Three quiet advantages",
        "items": [
            {"text": "One size, every mode", "detail": "Ship, rail and truck share a single standard"},
            {"text": "Sealed at the factory", "detail": "Theft and damage fell sharply"},
            {"text": "Cranes, not crews", "detail": "A ship turns around in a day, not a week"},
        ],
    }}}),
    ("b15", 48, "dip_to_black", "video", {
        "src": "demo/harbor-drift.mp4",
        "camera": {"move": "push_in", "start_scale": 1.0, "end_scale": 1.1, "ease": "easeOut"},
        "credit": "Footage: demo clip (procedural)",
    }),
]

captions_text = [
    "In 1956, a converted tanker left Newark with 58 metal boxes on deck.",
    "Today, most of what you own spent part of its life inside one.",
    "The idea came from a trucker who hated waiting at the docks.",
    "The busiest ports now move tens of millions of boxes a year.",
    "And the growth curve barely flinched, even after 2009.",
    "One standard, a few decades, and distance stopped mattering.",
    "Loading costs collapsed almost overnight.",
    "The map of trade was redrawn around a handful of mega-ports.",
    "So why did the box win so completely?",
]


def main():
    beats = []
    f = 0
    for bid, dur, trans, kind, extra in beats_spec:
        beat = {
            "id": bid,
            "start_frame": f,
            "duration_frames": dur,
            "kind": kind,
            "src": None,
            "camera": {"move": "static", "start_scale": 1.0, "end_scale": 1.0, "ease": "easeInOut"},
            "graphic": None,
            "overlay": None,
            "transition_in": trans,
            "credit": None,
        }
        for k, v in extra.items():
            if k == "camera":
                beat["camera"].update(v)
            else:
                beat[k] = v
        beats.append(beat)
        f += dur
    total = f

    # Spread captions evenly with small gaps.
    captions = []
    span = total - 30
    each = span // len(captions_text)
    for i, text in enumerate(captions_text):
        s = 15 + i * each
        captions.append({"start_frame": s, "end_frame": s + each - 6, "text": text})

    plan = {
        "video_id": "demo-container-shipping",
        "fps": FPS,
        "width": 1920,
        "height": 1080,
        "duration_frames": total,
        "palette": {
            "background": "#0E0F12",
            "surface": "#1A1C22",
            "text": "#F3F1EA",
            "muted": "#9A9890",
            "accent": "#E8B44A",
            "accent_2": "#4FA3A5",
            "negative": "#D9614C",
        },
        "typography": {
            "heading": "Caladea, Georgia, 'Times New Roman', serif",
            "body": "Inter, 'Helvetica Neue', Arial, sans-serif",
            "numeric": "'Inter Display', Inter, 'Helvetica Neue', Arial, sans-serif",
        },
        "beats": beats,
        "captions": captions,
        "burn_in_captions": True,
        "audio": [{"src": "demo/music-bed.m4a", "start_frame": 0, "volume": 0.6}],
    }
    OUT.write_text(json.dumps(plan, indent=2, ensure_ascii=False) + "\n")
    print(f"wrote {OUT} ({total} frames, {total / FPS:.1f} s, {len(beats)} beats)")




# ---------------------------------------------------------------- v1.1 demo
#
# public/demo/demo-plan-v11.json: an evidence-led segment about a FICTIONAL carrier
# ("Northwind Freight Co.") that exercises every v1.1 feature: the seven new components,
# graphics composited over darkened backdrops, graphic_overlays on an image beat, sync
# (land / highlight / reveal / hit) anchored to narration words, word_highlight captions,
# and the texture layer. All outlets, people and figures are invented.
# Also writes demo-plan-v11-vertical.json (1080x1920) to check Shorts-style captions.

OUT_V11 = OUT.parent / "demo-plan-v11.json"
OUT_V11_VERTICAL = OUT.parent / "demo-plan-v11-vertical.json"

PALETTE = {
    "background": "#0E0F12", "surface": "#1A1C22", "text": "#F3F1EA", "muted": "#9A9890",
    "accent": "#E8B44A", "accent_2": "#4FA3A5", "negative": "#D9614C",
}
TYPOGRAPHY = {
    "heading": "Caladea, Georgia, 'Times New Roman', serif",
    "body": "Inter, 'Helvetica Neue', Arial, sans-serif",
    "numeric": "'Inter Display', Inter, 'Helvetica Neue', Arial, sans-serif",
}


def backdrop(src, kind="image", dim=0.6, blur=0.0, move="push_in", s0=1.0, s1=1.08):
    return {"kind": kind, "src": src, "dim": dim, "blur": blur,
            "camera": {"move": move, "start_scale": s0, "end_scale": s1, "ease": "easeInOut"}}


# (id, frames, transition, kind, extra, narration, syncs)
# syncs: (event, word, target) -> frame = start of that narration word (first match).
V11_BEATS = [
    ("n01", 126, "hard_cut", "graphic", {
        "graphic": {"component": "headline", "props": {
            "style": "newspaper",
            "publication": "The Morning Ledger",
            "date": "Tuesday, March 12, 2024",
            "headline": "Northwind Freight Warns of Record Losses as Container Rates Collapse",
            "deck": "The carrier says weak demand and a glut of new ships could wipe out two years of profit.",
            "byline": "By a staff reporter",
            "highlight": "Record Losses",
            "source": "Illustrative recreation · fictional publication",
        }},
        "backdrop": backdrop("demo/harbor-drift.mp4", kind="video", dim=0.55, blur=6),
     }, "The warning came in March: record losses, and rates in free fall.",
     [("highlight", "record", None)]),

    ("n02", 120, "crossfade", "image", {
        "src": "demo/harbor.jpg",
        "camera": {"move": "static"},
        "graphic_overlays": [
            {"component": "lower_third", "start_frame": 6, "duration_frames": 56,
             "props": {"title": "Dana Okafor", "subtitle": "Chief Executive · Northwind (fictional)"}},
            {"component": "number_callout", "start_frame": 52, "duration_frames": None,
             "props": {"value": 41, "suffix": "%", "label": "fall in spot container rates in ten weeks", "position": "right"}},
        ],
        "credit": "Illustration: demo asset (procedural)",
     }, "Its chief executive had watched spot rates fall forty-one percent in ten weeks.",
     [("land", "forty-one", None)]),

    ("n03", 150, "crossfade", "graphic", {
        "graphic": {"component": "document", "props": {
            "title": "Quarterly Report (Illustrative Excerpt)",
            "issuer": "Northwind Freight Co. · fictional",
            "page_label": "Page 37",
            "lines": [
                "Item 1A. Risk Factors (continued)",
                "Our results depend on spot and contract rates for container transport, which have historically been volatile and may decline further.",
                "During the quarter, average realised rates on our principal lanes fell substantially compared with the prior year period.",
                "Our revolving credit facility contains covenants that we may fail to satisfy if current market conditions persist.",
                "If we are unable to refinance or amend these facilities, we may not have sufficient liquidity to meet our obligations as they come due.",
                "Any such event could require us to sell assets, suspend services or seek protection from creditors.",
                "We continue to evaluate strategic alternatives, including asset sales and capital raises.",
            ],
            "highlight": {"line": 4, "text": "we may not have sufficient liquidity to meet our obligations"},
            "zoom_to_highlight": True,
            "source": "Illustrative filing · fictional company",
        }},
        "backdrop": backdrop("demo/archive.jpg", dim=0.62, blur=10),
     }, "Buried on page thirty-seven was one sentence: it may not have the cash to survive.",
     [("highlight", "may", None)]),

    ("n04", 126, "whip", "graphic", {
        "graphic": {"component": "news_card", "props": {
            "kind": "transcript",
            "outlet": "Q1 earnings call · transcript",
            "date": "April 24, 2024",
            "speaker": "Dana Okafor",
            "role": "Chief Executive Officer (fictional)",
            "text": "We are not going to pretend this is a normal cycle. Demand has not come back, and we are cutting capacity by a fifth before the summer.",
            "highlight": "cutting capacity by a fifth",
            "source": "Illustrative transcript",
        }},
        "backdrop": backdrop("demo/skyline.jpg", dim=0.45, blur=6, move="pan_right", s0=1.14, s1=1.14),
     }, "On the call, she said it plainly: capacity, cut by a fifth.",
     [("highlight", "capacity,", None)]),

    ("n05", 111, "hard_cut", "graphic", {
        "graphic": {"component": "ticker", "props": {
            "symbol": "NWFT",
            "name": "Northwind Freight Co. (fictional)",
            "price": 18.42,
            "change": -6.11,
            "change_pct": -24.9,
            "points": [24.53, 24.9, 24.4, 24.7, 23.9, 23.1, 21.6, 20.2, 19.6, 18.9, 19.3, 18.42],
            "date": "Close · April 25",
            "source": "Illustrative price data",
        }},
        "backdrop": backdrop("demo/bokeh.jpg", dim=0.45, blur=4, move="push_in", s0=1.0, s1=1.1),
     }, "The stock closed at eighteen forty-two, down a quarter in a day.",
     [("land", "forty-two,", None), ("hit", "forty-two,", None)]),

    ("n06", 150, "crossfade", "graphic", {
        "graphic": {"component": "route_map", "props": {
            "kicker": "Core network",
            "title": "Three of five lanes, suspended",
            "map_src": "demo/mapplate.jpg",
            "points": [
                {"x": 0.30, "y": 0.62, "label": "Port Alder"},
                {"x": 0.55, "y": 0.42, "label": "Kestrel Bay"},
                {"x": 0.80, "y": 0.30, "label": "Marlow Point"},
                {"x": 0.70, "y": 0.75, "label": "Isle Varn"},
                {"x": 0.14, "y": 0.38, "label": "Southgate"},
            ],
            "routes": [
                {"from": 0, "to": 1},
                {"from": 1, "to": 2, "tone": "negative", "dashed": True},
                {"from": 1, "to": 3, "tone": "negative", "dashed": True},
                {"from": 0, "to": 4, "tone": "negative", "dashed": True},
            ],
            "region_label": "Invented geography · demo",
            "source": "Network: fictional",
        }},
     }, "Its main lane survived. Three others were suspended within a month.",
     [("reveal", "main", "0"), ("reveal", "Three", "1"), ("reveal", "others", "2"), ("reveal", "suspended", "3")]),

    ("n07", 105, "whip", "graphic", {
        "graphic": {"component": "headline", "props": {
            "style": "wire",
            "publication": "Harbor Business Wire",
            "date": "12 MAR 2024 · 09:41 UTC",
            "headline": "Northwind Freight suspends dividend, seeks emergency credit line",
            "deck": "Carrier in talks with lenders; shares halted pending announcement.",
            "highlight": "emergency credit line",
            "source": "Illustrative wire item · fictional agency",
        }},
        "backdrop": backdrop("demo/harbor-drift.mp4", kind="video", dim=0.7, blur=10),
     }, "Then the wire flashed: dividend gone, emergency credit sought.",
     [("highlight", "emergency", None)]),

    ("n08", 96, "crossfade", "graphic", {
        "graphic": {"component": "big_number", "props": {
            "kicker": "Debt maturing",
            "value": 2.4, "prefix": "$", "suffix": "B",
            "label": "due within eighteen months",
            "context": "More than the company's entire market value.",
            "source": "Illustrative figure",
        }},
        "backdrop": backdrop("demo/desert.jpg", dim=0.68, blur=6, move="pull_out", s0=1.12, s1=1.0),
     }, "Two point four billion dollars, due within eighteen months.",
     [("land", "billion", None), ("hit", "billion", None)]),

    ("n09", 105, "hard_cut", "graphic", {
        "graphic": {"component": "news_card", "props": {
            "kind": "post",
            "speaker": "M. Reyes",
            "role": "Independent freight analyst",
            "outlet": "public post",
            "date": "9:12 AM · Apr 26, 2024",
            "text": "If Northwind can't refinance by Q3, the whole Pacific lane network reprices overnight. Every importer on those routes should be hedging now.",
            "highlight": "reprices overnight",
        }},
        "backdrop": backdrop("demo/bokeh.jpg", dim=0.62, blur=12, move="pan_left", s0=1.12, s1=1.12),
     }, "Analysts warned the whole network could reprice overnight.",
     [("highlight", "reprice", None)]),

    ("n10", 102, "crossfade", "graphic", {
        "graphic": {"component": "bullet_list", "props": {
            "kicker": "The options",
            "title": "Three ways out",
            "items": [
                {"text": "Sell the terminal stake", "detail": "Fast cash, but it gives up the best asset"},
                {"text": "Merge with a rival", "detail": "If anyone will take the debt"},
                {"text": "Ask lenders for time", "detail": "And hope rates recover first"},
            ],
        }},
        "backdrop": backdrop("demo/harbor.jpg", dim=0.58, blur=12),
     }, "Three ways out: sell, merge, or beg for time.",
     [("reveal", "sell,", "0"), ("reveal", "merge,", "1"), ("reveal", "beg", "2")]),

    ("n11", 66, "whip", "video", {
        "src": "demo/harbor-drift.mp4",
        "camera": {"move": "push_in", "start_scale": 1.0, "end_scale": 1.5, "ease": "easeIn"},
        "graphic_overlays": [
            {"component": "number_callout", "start_frame": 4,
             "props": {"value": 21, "suffix": " days", "label": "until the first payment falls due", "position": "left", "tone": "negative"}},
        ],
     }, "And the clock was running: twenty-one days.",
     [("land", "twenty-one", None)]),

    ("n12", 105, "dip_to_black", "graphic", {
        "graphic": {"component": "headline", "props": {
            "style": "web",
            "publication": "The Freight Desk",
            "date": "April 27, 2024",
            "byline": "Analysis",
            "headline": "What Northwind's crisis means for every importer",
            "deck": "Shipping costs are about to swing again. Here is who pays, and when.",
            "highlight": "every importer",
        }},
        "backdrop": backdrop("demo/skyline.jpg", dim=0.62, blur=8),
     }, "So what does it mean for every importer? That's next.",
     [("highlight", "every", None)]),
]


def _norm(w):
    return "".join(ch for ch in w.lower() if ch.isalnum() or ch == "-")


def narrate(start, dur, text):
    """Synthetic word timings: ~3 words/s, starting 8 frames in, squeezed to fit the beat."""
    words = text.split()
    lens = [6 + 0.8 * len(w) for w in words]
    avail = dur - 14
    scale = min(1.0, avail / sum(lens))
    out, f = [], start + 8.0
    for w, l in zip(words, lens):
        d = l * scale
        out.append({"text": w, "start_frame": int(round(f)), "end_frame": int(round(f + d))})
        f += d
    return out


def build_v11(width=1920, height=1080, beats_spec=V11_BEATS, video_id="demo-v11-northwind"):
    beats, captions = [], []
    f = 0
    for bid, dur, trans, kind, extra, narration, syncs in beats_spec:
        beat = {
            "id": bid, "start_frame": f, "duration_frames": dur, "kind": kind, "src": None,
            "camera": {"move": "static", "start_scale": 1.0, "end_scale": 1.0, "ease": "easeInOut"},
            "graphic": None, "overlay": None, "transition_in": trans, "credit": None,
            "backdrop": None, "graphic_overlays": [], "sync": [],
        }
        for k, v in extra.items():
            if k == "camera":
                beat["camera"].update(v)
            else:
                beat[k] = v
        words = narrate(f, dur, narration)
        for event, word, target in syncs:
            hit = next(w for w in words if _norm(w["text"]) == _norm(word))
            beat["sync"].append({"frame": hit["start_frame"] - f, "event": event, "target": target})
        captions.append({"start_frame": words[0]["start_frame"], "end_frame": min(f + dur - 2, words[-1]["end_frame"] + 8),
                         "text": narration, "words": words})
        beats.append(beat)
        f += dur
    return {
        "schema_version": "1.1",
        "video_id": video_id,
        "fps": FPS, "width": width, "height": height, "duration_frames": f,
        "palette": PALETTE, "typography": TYPOGRAPHY,
        "beats": beats,
        "captions": captions,
        "burn_in_captions": True,
        "caption_style": "word_highlight",
        "texture": {"grain": 0.07, "vignette": 0.4, "drift": True, "motion_blur": True},
        "audio": [{"src": "demo/music-bed.m4a", "start_frame": 0, "volume": 0.5}],
    }


def main_v11():
    plan = build_v11()
    OUT_V11.write_text(json.dumps(plan, indent=2, ensure_ascii=False) + "\n")
    print(f"wrote {OUT_V11} ({plan['duration_frames']} frames, {plan['duration_frames'] / FPS:.1f} s, {len(plan['beats'])} beats)")
    # Vertical check: an image beat with overlays plus a composited graphic, Shorts captions.
    vertical = build_v11(1080, 1920, [V11_BEATS[1], V11_BEATS[7]], "demo-v11-vertical")
    OUT_V11_VERTICAL.write_text(json.dumps(vertical, indent=2, ensure_ascii=False) + "\n")
    print(f"wrote {OUT_V11_VERTICAL}")


if __name__ == "__main__":
    main()
    main_v11()
