"""Style frames and a sequence board for the Look system (docs/LOOK.md), rendered with the REAL renderer and kit.

    PYTHONPATH=. python tools/look_boards.py --media <public dir with ep01 media> [--out out/look]

1. style_frames.jpg: the same four ep01 story moments ($22B vs $11.5B, "swept daily", the Cayman company, a hero
   number) in every world they belong in: one row per moment, one column per world.
2. sequence_board.jpg: a plausible 2-minute ep01 sequence (2:00-4:00) planned by `studio.look.assign_worlds`, read
   left to right, with each frame's time, world and move, and the distinctness numbers for the 16 frames.

Every frame is a RenderPlan beat with a `world` and goes through renderer/stills.mjs, so what the boards show is what
an episode renders. No image generation: the worlds are code, the pictures are ep01's licensed media.
"""
from __future__ import annotations

import argparse
import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
RENDERER = ROOT / "renderer"
FPS = 30
BEAT = 120        # frames per frame-beat
AT = 100          # the still is taken here (every sync has landed and settled)

SEC_DECK = "MileagePlus investor presentation"

# ------------------------------------------------------------------------------------------------ the moments

COMPARISON = {"kicker": "June 12, 2020", "title": "One program vs. all of United", "count": "pop",
              "left": {"label": "MileagePlus, by United's math", "value": 21.9, "prefix": "$", "suffix": "B", "decimals": 1,
                       "caption": "12 × 2019 EBITDA", "tone": "accent"},
              "right": {"label": "All United shares", "value": 11.5, "prefix": "$", "suffix": "B", "decimals": 1,
                        "caption": "$39.66 × 290.4M shares"},
              "source": "United 8-K and 424B5, June 2020"}
SWEPT = {"text": "swept daily into a segregated collection account", "highlight": "swept daily",
         "source": f"{SEC_DECK} · slide 31", "doc_label": "The rent", "thumb_src": "thumbs/ev43.jpg",
         "thumb_mark": {"x": 0.2937, "y": 0.4476, "w": 0.4132, "h": 0.0257}}
CAYMAN_PROP = {"src": "photos/b16_georgetown_harbour.jpg", "style": "print", "aspect": "landscape", "side": "left",
               "title": "George Town", "subtitle": "Grand Cayman", "pill": "Cayman Islands", "treatment": "color"}
CAYMAN_PIPE = {"state": "S3", "from_state": "S3", "accent": "box", "focus": "all", "from_focus": "all", "light": [],
               "hide": [], "reveal": [], "labels": {}, "copies": [], "copy_notes": []}
CAYMAN_MAP = {"kicker": "June 2020", "title": "Where the program went", "projection": "mercator",
              "view": {"bbox": [-96, 14, -72, 44]},
              "hubs": [{"code": "ORD", "label": "Chicago · United", "label_side": "left"},
                       {"code": "GCM", "label": "George Town · the new company", "label_side": "right"}],
              "routes": [{"from": "ORD", "to": "GCM"}], "draw_seconds": 0.6, "label_mode": "hubs",
              "highlight_regions": [{"code": "CYM", "tone": "accent"}], "source": "United 8-K, June 2020"}
HERO = {"value": 5.0, "prefix": "$", "suffix": "B", "decimals": 0, "count": "pop", "pill": "June 25, 2020",
        "sub": "borrowed against the frequent flyer program", "tone": "ink", "source": "United 8-K"}

CAPTIONS = {
    "cmp": "worth almost twice the whole airline",
    "swept": "the cash was swept daily",
    "cay": "a new company in the Cayman Islands",
    "hero": "five billion dollars, against the miles",
}


def g(comp: str, props: dict, sync: list | None = None) -> dict:
    return {"kind": "graphic", "graphic": {"component": comp, "props": props}, "sync": sync or []}


SYNC = {"comparison": [{"frame": 18, "event": "land", "target": "right"}],
        "doc_quote": [{"frame": 16, "event": "highlight"}],
        "hero_number": [{"frame": 14, "event": "land"}],
        "money_pipe": [], "photo_prop": [], "route_map": [], "bar_chart": [{"frame": 10, "event": "reveal", "target": "0"},
                                                                             {"frame": 22, "event": "reveal", "target": "1"}]}

WORLD_COLS = ["vault", "desk", "archive", "map", "street", "spotlight"]
WORLD_TITLE = {"vault": "The Vault", "desk": "The Desk", "archive": "The Archive", "map": "The Map Room",
               "street": "The Street", "spotlight": "The Spotlight"}

# (row, world) -> (component, props, world extras)
STYLE = {
    ("cmp", "vault"): ("comparison", COMPARISON, {}),
    ("cmp", "desk"): ("comparison", COMPARISON, {"props": ["clip", "pen"]}),
    ("cmp", "archive"): ("comparison", COMPARISON, {}),
    ("cmp", "street"): ("comparison", COMPARISON, {"photo": "stills/b11_scla_parked.jpg"}),
    ("cmp", "spotlight"): ("comparison", COMPARISON, {"field": "cobalt"}),
    ("swept", "vault"): ("doc_quote", SWEPT, {}),
    ("swept", "desk"): ("doc_quote", SWEPT, {"props": ["clip", "stamp", "pen"]}),
    ("swept", "archive"): ("doc_quote", SWEPT, {}),
    ("swept", "spotlight"): ("doc_quote", {**SWEPT, "thumb_src": None, "thumb_mark": None}, {"field": "oxblood"}),
    ("cay", "vault"): ("money_pipe", CAYMAN_PIPE, {}),
    ("cay", "desk"): ("photo_prop", CAYMAN_PROP, {"props": ["clip", "stamp"]}),
    ("cay", "archive"): ("photo_prop", {**CAYMAN_PROP, "treatment": "duotone"}, {}),
    ("cay", "map"): ("route_map", CAYMAN_MAP, {}),
    ("cay", "street"): (None, None, {"photo": "photos/b16_georgetown_harbour.jpg", "kicker": "Grand Cayman",
                                     "title": "George Town"}),
    ("hero", "vault"): ("hero_number", HERO, {}),
    ("hero", "desk"): ("hero_number", HERO, {"props": ["clip", "stamp"]}),
    ("hero", "archive"): ("hero_number", HERO, {}),
    ("hero", "street"): ("hero_number", HERO, {"photo": "stills/b01_ual_planes_ord_2020.jpg"}),
    ("hero", "spotlight"): ("hero_number", HERO, {"field": "amber"}),
}
ROWS = [("cmp", "$22B vs $11.5B"), ("swept", "\u201cswept daily\u201d"), ("cay", "The Cayman company"), ("hero", "A hero number")]


def _clean(p: dict) -> dict:
    return {k: v for k, v in p.items() if v is not None}


def style_beats() -> tuple[list[dict], list[tuple[str, str, int]]]:
    beats, cells = [], []
    for row, _ in ROWS:
        for w in WORLD_COLS:
            spec = STYLE.get((row, w))
            if not spec:
                continue
            comp, props, extra = spec
            world = {"name": w, "temp": 0.2, "seed": f"{row}-{w}", **extra}
            if comp is None:
                b = {"kind": "image", "src": extra["photo"], "graphic": None, "sync": []}
                world = {k: v for k, v in world.items() if k != "photo"}
            else:
                b = g(comp, _clean(props), SYNC.get(comp))
            b["world"] = world
            b["caption"] = CAPTIONS[row]
            beats.append(b)
            cells.append((row, w, len(beats) - 1))
    return beats, cells


# ------------------------------------------------------------------------------------------------ the sequence

def sequence_shots() -> list[dict]:
    """ep01 2:00-4:00 as the planner would shoot it with worlds: each shot is (start s, component/kind, props,
    world hints). The WORLD of each shot is left to studio.look.assign_worlds; only Street media and the set pieces
    are given."""
    S = []

    def add(dur, kind, comp, props, caption, move, **world):
        S.append({"dur": dur, "kind": kind, "component": comp, "props": props, "caption": caption, "move": move, "hint": world})

    add(7, "image", None, "stills/b11_scla_parked.jpg", "by June, half the fleet sat parked", "footage_full", kicker="Victorville, 2020", title="Parked")
    add(8, "graphic", "doc_quote", {"text": "Multiplying MPH 2019 EBITDA by a factor of 12 equates to a MileagePlus valuation of approximately $21.9 billion.",
                                    "highlight": "approximately $21.9 billion", "source": "United Airlines · Form 8-K · June 15, 2020", "doc_label": "Item 8.01"},
        "United's first answer was a price tag", "doc_pull")
    add(9, "graphic", "comparison", COMPARISON, "worth almost twice the whole airline", "chart_versus")
    add(6, "graphic", "hero_number", {"value": 1.9, "suffix": "×", "decimals": 1, "count": "pop", "pill": "$21.9B ÷ $11.5B",
                                      "sub": "by United's own arithmetic", "tone": "accent"}, "nearly twice, by its own arithmetic", "hero_field")
    add(9, "graphic", "money_pipe", {"state": "S1", "from_state": "S1", "accent": "card", "focus": "all", "from_focus": "all", "light": [], "hide": [],
                                     "reveal": [], "labels": {}, "copies": [], "copy_notes": []}, "to see how, follow one swipe", "diagram_full")
    add(8, "graphic", "doc_quote", {"text": "Partner buys 15K miles at $0.02 per mile … MPH buys seat from United for $0.01 per mile",
                                    "highlight": "$0.02 per mile", "source": f"{SEC_DECK} · slide 11", "doc_label": "Illustrative example",
                                    "thumb_src": "thumbs/ev09.jpg", "thumb_mark": {"x": 0.3556, "y": 0.6048, "w": 0.2894, "h": 0.0306}},
        "two cents a mile in, one cent out", "doc_pull")
    add(8, "graphic", "money_pipe", {"state": "S2", "from_state": "S2", "accent": "reservoir", "focus": "reservoir", "from_focus": "reservoir",
                                     "light": [], "hide": [], "reveal": [], "labels": {}, "copies": [], "copy_notes": []},
        "and the miles nobody cashed in", "diagram_punch")
    add(8, "graphic", "bar_chart", {"kicker": "The 2008–09 recession", "title": "How far revenue fell",
                                    "bars": [{"label": "United", "value": 19}, {"label": "MileagePlus", "value": 2, "highlight": True}],
                                    "value_suffix": "%", "decimals": 0, "orientation": "horizontal", "max": 20, "count": "pop",
                                    "source": f"{SEC_DECK}, June 2020"}, "in 2008, United's revenue fell nineteen percent", "chart_versus")
    add(6, "video", None, "clips/v_splitflap_changi_1.mp4", "the program barely moved", "footage_detail")
    add(9, "graphic", "money_pipe", CAYMAN_PIPE, "so the deal was built like a vault", "diagram_change")
    add(8, "graphic", "route_map", CAYMAN_MAP, "a new company, in the Cayman Islands", "route", set_piece=True)
    add(8, "graphic", "doc_quote", SWEPT, "they took their cut first, swept daily", "doc_pull")
    add(7, "image", None, "photos/b16_georgetown_harbour.jpg", "far from any United bankruptcy court", "footage_full", kicker="Grand Cayman", title="George Town")
    add(7, "graphic", "doc_quote", {"text": "Events of default: … Exit, termination or cancellation of the MileagePlus program",
                                    "highlight": "Exit, termination or cancellation", "source": f"{SEC_DECK} · slide 33", "doc_label": "The tripwire"},
        "last, the tripwire", "doc_pull")
    add(8, "graphic", "money_pipe", {"state": "S4", "from_state": "S4", "accent": "ownership", "focus": "all", "from_focus": "all",
                                     "light": [], "hide": [], "reveal": ["ownership"], "labels": {}, "copies": [], "copy_notes": []},
        "and who owned the company? United did", "diagram_full")
    add(8, "graphic", "hero_number", {"value": 6.8, "prefix": "$", "suffix": "B", "decimals": 1, "count": "pop", "pill": "At closing",
                                      "sub": "the banks raised the loan", "tone": "ink"}, "the banks lent six point eight billion", "hero_ink")
    return S


# ------------------------------------------------------------------------------------------------ plans and stills

def base_plan(video_id: str, beats: list[dict], fps: int = FPS) -> dict:
    v9 = json.loads((ROOT / "out" / "ep01" / "v9_plan.json").read_text())
    out, caps, t = [], [], 0
    for i, b in enumerate(beats):
        dur = b.pop("frames", BEAT)
        cap = b.pop("caption", None)
        beat = {"id": f"L{i + 1:02d}", "start_frame": t, "duration_frames": dur, "camera": {"move": "static", "start_scale": 1, "end_scale": 1,
                "ease": "easeInOut"}, "transition_in": "hard_cut", "credit": None, "graphic_overlays": [], "reveal_frame": 0, **b}
        out.append(beat)
        if cap:
            words = cap.split()
            span = max(1, dur - 10)
            ws = [{"text": w, "start_frame": t + 4 + int(span * k / len(words)), "end_frame": t + 4 + int(span * (k + 1) / len(words))}
                  for k, w in enumerate(words)]
            caps.append({"start_frame": t + 2, "end_frame": t + dur, "text": cap, "words": ws})
        t += dur
    stage = dict(v9["stage"])
    stage["chapters"] = [{"start_frame": 0, "label": "The price tag", "number": 2}]
    return {"schema_version": "1.3", "video_id": video_id, "fps": fps, "width": 1920, "height": 1080, "duration_frames": t,
            "palette": v9["palette"], "typography": v9["typography"], "beats": out, "captions": caps, "burn_in_captions": True,
            "caption_style": "word_highlight", "caption_preset": "documentary", "emphasis": [], "graphics": v9["graphics"],
            "texture": v9["texture"], "brand": v9["brand"], "stage": stage, "audio": [], "sequences": [], "motion": {"micro": True, "carry_frames": 20}}


def stage_public(media: Path, dst: Path) -> Path:
    """A public dir for the boards: the renderer's fonts and geodata plus links to the episode media folders."""
    dst.mkdir(parents=True, exist_ok=True)
    links = {"fonts": RENDERER / "public" / "fonts", "geo": RENDERER / "public" / "geo"}
    for sub in ("photos", "stills", "thumbs", "clips"):
        if (media / sub).exists():
            links[sub] = media / sub
    for name, src in links.items():
        p = dst / name
        if p.is_symlink() or p.exists():
            continue
        os.symlink(src, p)
    return dst


def render_stills(plan: dict, public: Path, work: Path, at: int = AT) -> list[Path]:
    work.mkdir(parents=True, exist_ok=True)
    pp = work / "plan.json"
    pp.write_text(json.dumps(plan, indent=1))
    frames = [b["start_frame"] + min(b["duration_frames"] - 1, at) for b in plan["beats"]]
    for f in work.glob("frame-*.png"):
        f.unlink()
    subprocess.run(["node", "stills.mjs", str(pp), str(work), "--public", str(public), "--frames", ",".join(map(str, frames))],
                   cwd=RENDERER, check=True)
    return [work / f"frame-{f:05d}.png" for f in frames]


# ------------------------------------------------------------------------------------------------ boards

def _fonts(work: Path) -> dict:
    from fontTools.ttLib import TTFont
    from PIL import ImageFont
    out = {}
    fdir = work / "fonts"
    fdir.mkdir(parents=True, exist_ok=True)
    for key, name in {"display": "archivo-black-latin-400-normal", "label": "dm-sans-latin-700-normal",
                      "body": "dm-sans-latin-500-normal", "serif": "playfair-display-latin-400-italic"}.items():
        ttf = fdir / f"{name}.ttf"
        if not ttf.exists():
            f = TTFont(RENDERER / "public" / "fonts" / f"{name}.woff2")
            f.flavor = None
            f.save(ttf)
        out[key] = str(ttf)
    return {k: (lambda size, p=v: ImageFont.truetype(p, size)) for k, v in out.items()}


INK, PAPER, ACCENT, RULE = (20, 22, 26), (238, 232, 220), (217, 130, 43), (190, 182, 166)


def _tracked(draw, xy, text, font, fill, track=0.18):
    x, y = xy
    for ch in text:
        draw.text((x, y), ch, font=font, fill=fill)
        x += draw.textlength(ch, font=font) + font.size * track
    return x


def style_board(stills: list[Path], cells: list[tuple[str, str, int]], out: Path, work: Path) -> Path:
    from PIL import Image, ImageDraw
    F = _fonts(work)
    tw, th, gap, left, top = 720, 405, 18, 430, 250
    cols = len(WORLD_COLS)
    W = left + cols * tw + (cols - 1) * gap + 70
    H = top + len(ROWS) * (th + gap) + 130
    img = Image.new("RGB", (W, H), PAPER)
    d = ImageDraw.Draw(img)
    d.text((70, 58), "LINE ITEM", font=F["display"](54), fill=INK)
    d.rectangle([70, 132, 118, 140], fill=ACCENT)
    _tracked(d, (134, 122), "THE LOOK SYSTEM · STYLE FRAMES", F["label"](26), INK)
    d.text((70, 168), "One style DNA, six worlds. The same four ep01 moments in every world they belong in. Real renderer, real kit components, licensed ep01 media; no generated images.",
           font=F["body"](27), fill=(70, 66, 58))
    for c, w in enumerate(WORLD_COLS):
        x = left + c * (tw + gap)
        _tracked(d, (x, top - 52), WORLD_TITLE[w].upper(), F["label"](24), INK)
    by = {(r, w): i for r, w, i in cells}
    for r, (row, label) in enumerate(ROWS):
        y = top + r * (th + gap)
        d.text((70, y + 8), label, font=F["serif"](38), fill=INK)
        d.rectangle([70, y + 64, 110, y + 69], fill=ACCENT)
        for c, w in enumerate(WORLD_COLS):
            x = left + c * (tw + gap)
            i = by.get((row, w))
            if i is None:
                d.rectangle([x, y, x + tw, y + th], outline=RULE, width=2)
                d.line([x, y + th, x + tw, y], fill=RULE, width=1)
                _tracked(d, (x + 24, y + th - 50), "NOT THIS WORLD'S JOB", F["label"](18), (150, 143, 130))
                continue
            im = Image.open(stills[i]).convert("RGB").resize((tw, th), Image.LANCZOS)
            img.paste(im, (x, y))
    d.text((70, H - 80), "Constant in every frame: Archivo Black figures, Playfair italic meaning lines, DM Sans tracked labels, the ember accent as the one mark, the ink caption tape, grain, square chrome.",
           font=F["body"](24), fill=(70, 66, 58))
    out.parent.mkdir(parents=True, exist_ok=True)
    img.save(out, quality=92)
    return out


def sequence_board(stills: list[Path], shots: list[dict], worlds: list[dict], stats: dict, out: Path, work: Path) -> Path:
    from PIL import Image, ImageDraw
    F = _fonts(work)
    cols, tw, th, gx, gy = 4, 880, 495, 22, 96
    rows = (len(stills) + cols - 1) // cols
    left, top = 70, 270
    W = left * 2 + cols * tw + (cols - 1) * gx
    H = top + rows * (th + gy) + 150
    img = Image.new("RGB", (W, H), PAPER)
    d = ImageDraw.Draw(img)
    d.text((70, 58), "LINE ITEM", font=F["display"](54), fill=INK)
    d.rectangle([70, 132, 118, 140], fill=ACCENT)
    _tracked(d, (134, 122), "SEQUENCE BOARD · EP01 2:00–4:00, WORLDS PLANNED BY studio.look", F["label"](26), INK)
    shares = stats.get("world_share", {})
    d.text((70, 168), "Read left to right. " + "  ·  ".join(f"{WORLD_TITLE[k]} {v:.0%}" for k, v in sorted(shares.items(), key=lambda x: -x[1]))
           + f"  ·  light grounds {stats.get('light_share', 0):.0%}", font=F["body"](27), fill=(70, 66, 58))
    t = 0.0
    for i, (p, s, w) in enumerate(zip(stills, shots, worlds)):
        r, c = divmod(i, cols)
        x, y = left + c * (tw + gx), top + r * (th + gy)
        im = Image.open(p).convert("RGB").resize((tw, th), Image.LANCZOS)
        img.paste(im, (x, y))
        mm = 120 + t
        tag = f"{int(mm // 60)}:{int(mm % 60):02d}"
        d.rectangle([x, y + th + 14, x + 8, y + th + 40], fill=ACCENT if w.get("set_piece") else INK)
        _tracked(d, (x + 20, y + th + 12), f"{tag}  {WORLD_TITLE[w['name']].upper()}", F["label"](22), INK)
        extra = "  · SET PIECE" if w.get("set_piece") else ""
        d.text((x + 20, y + th + 44), f"{s['move']}{extra}  ·  temp {w.get('temp', 0) + 0.0:+.1f}".replace("-0.0", "+0.0"), font=F["body"](21), fill=(95, 90, 80))
        t += s["dur"]
    dist = stats.get("distinct", {})
    if dist:
        d.text((70, H - 90), f"Distinctness of these frames: sameness {dist.get('sameness_designed', '-')}/100 (ep01 v8 slice: "
               f"{stats.get('v8_sameness', '-')}, v9: {stats.get('v9_sameness', '-')}); one-ground share {dist.get('designed_ground_share', 0):.0%}; "
               f"light share {dist.get('designed_light_share', 0):.0%}; consecutive mean d {dist.get('designed_consecutive_mean_d', 0):.2f}.",
               font=F["body"](24), fill=(70, 66, 58))
    img.save(out, quality=92)
    return out


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--media", type=Path, required=True, help="a public dir with ep01 photos/, stills/, thumbs/, clips/")
    ap.add_argument("--out", type=Path, default=ROOT / "out" / "look")
    ap.add_argument("--work", type=Path, default=None, help="scratch dir for plans and stills")
    ap.add_argument("--only", choices=["style", "sequence"], default=None)
    a = ap.parse_args(argv)
    work = a.work or (a.out / "_work")
    public = stage_public(a.media, work / "public")
    if a.only in (None, "style"):
        beats, cells = style_beats()
        plan = base_plan("look_style_frames", beats)
        stills = render_stills(plan, public, work / "style")
        print(style_board(stills, cells, a.out / "style_frames.jpg", work))
    if a.only in (None, "sequence"):
        from studio.editorial.distinct import Desc, describe, distance  # noqa: F401
        from studio.look import assign_worlds, world_spec
        shots = sequence_shots()
        t, plan_shots = 0.0, []
        for s in shots:
            plan_shots.append({"id": f"q{len(plan_shots) + 1:02d}", "start": t, "end": t + s["dur"], "component": s["component"],
                               "kind": s["kind"], "move": s["move"], "set_piece": bool(s["hint"].get("set_piece")),
                               "real": s["kind"] in ("image", "video")})
            t += s["dur"]
        # ep01 acts 2-4 of 8: their temperatures on the whole film's arc (an excerpt has no arc of its own)
        from studio.look import temperatures, specs_for
        film = temperatures([(0, "")] * 8)
        assign, report = assign_worlds(plan_shots, chapters=[(0.0, "The price tag"), (30.0, "The machine"), (69.0, "The vault")],
                                       temps=film[1:4])
        specs = specs_for(assign, report)
        beats, worlds = [], []
        for s, ps in zip(shots, plan_shots):
            w = dict(specs[ps["id"]])
            w.update({k: v for k, v in s["hint"].items() if k in ("kicker", "title")})
            worlds.append(w)
            if s["kind"] == "graphic":
                b = g(s["component"], _clean(s["props"]), SYNC.get(s["component"]))
            else:
                b = {"kind": s["kind"], "src": s["props"], "graphic": None, "sync": []}
            b["world"] = w
            b["caption"] = s["caption"]
            beats.append(b)
        plan = base_plan("look_sequence", beats)
        stills = render_stills(plan, public, work / "sequence")
        # distinctness of the board's own frames (one sample per shot, each its own "shot")
        import numpy as np
        from PIL import Image
        from studio.editorial.distinct import distinctness
        frames = np.stack([np.asarray(Image.open(p).convert("RGB").resize((256, 144))) for p in stills])
        ids = [f"q{i + 1:02d}" for i in range(len(stills))]
        _, dstats = distinctness(frames, 1.0, [(i, i + 1, i + 0.5, ids[i]) for i in range(len(stills))], designed=set(ids))
        stats = {**report, "distinct": dstats}
        for v, f in (("v8", "distp_v8.json"), ("v9", "distp_v9.json")):
            p = work / f
            if p.exists():
                stats[f"{v}_sameness"] = json.loads(p.read_text())["stats"].get("sameness_designed")
        (a.out / "sequence_board.json").write_text(json.dumps({"worlds": worlds, "report": report, "distinct": dstats}, indent=1))
        print(sequence_board(stills, shots, worlds, stats, a.out / "sequence_board.jpg", work))
    return 0


if __name__ == "__main__":
    sys.exit(main())
