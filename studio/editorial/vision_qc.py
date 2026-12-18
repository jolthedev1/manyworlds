"""Vision-model review of a rendered cut, one beat at a time.

For each beat: 2-3 frames from the render, the narration spoken over it, the lines either side and the
whole script go to a low-cost multimodal model (STUDIO_VISION_QC_MODEL, default claude-haiku-5-5 via the
usual studio.llm client), which returns a structured verdict: does the picture fit the line (0-10), does
it contradict the words, can its text be read on a phone, is it good-looking, does it show AI-slop
tells, and one concrete fix. Verdicts are cached on disk by a hash of the frames, the words and the
prompt version, so a rerun on an unchanged cut costs nothing and an edited cut only pays for the beats
that changed. The model is a second opinion for what pixels can't measure (relevance, contradiction,
taste); the deterministic checks in cut_qc stay the gate.
"""
from __future__ import annotations

import hashlib
import json
import os
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from pydantic import BaseModel, Field

from .cut_qc import SEVERITY_RANK, Finding, grab

PROMPT_VERSION = "vqc-5"
DEFAULT_MODEL = "claude-haiku-5-5"

SYSTEM = """You are the picture editor and QC reviewer for a premium finance explainer channel (think \
Wendover Productions, Modern MBA, Bloomberg Quicktake). You review one shot of a rendered video at a time: \
you see 2-3 frames from the shot, in order, and the exact narration spoken while it is on screen.

Be strict and specific; a polite score helps nobody. Score against what a top channel would ship:
- relevance: does the picture show what THIS line is about (10 = the exact thing named: the document, the \
company, the number, the place; 5 = loosely on topic, generic mood; 0 = unrelated or misleading)
- contradiction / contradicts: only when something on screen states or implies the opposite of, or a \
different number/name/date/claim from, what is said. Rounded narration ("about twenty two billion" over \
$21.9B) agrees. A line that negates something ("Not a plane.") may deliberately show that thing, and a \
metaphor or mood mismatch is a relevance problem, not a contradiction. If they agree, leave contradiction \
empty and contradicts false
- legibility: could a viewer on a phone read every piece of text that matters in the time given (10 = \
large, high contrast, or no text needed; 3 = tiny labels, smeared or moving document text). Score only the \
text on screen; missing labels are a relevance issue
- aesthetic: composition and finish (penalise big empty areas, tiny or skinny chart elements, cramped or \
clashing type, low-resolution or blurry upscales, flat stock-photo feel)
- slop_signs: concrete AI-generation tells you can see (warped hands or faces, melted objects, garbled \
or fake text, impossible machinery e.g. wrong engine count, plastic over-smooth look, duplicated limbs). \
Empty list if none. Do not list stylisation as slop when it is deliberate and consistent.
- fix: one concrete, buildable change (what to show instead, or how to change the graphic).

Context you are given and must respect:
- PROVENANCE. Each shot says whether its picture is REAL (licensed or public-domain photos and footage, often \
archival), GENERATED (made by an image or video model) or CODED (drawn by the renderer: charts, diagrams, type). \
slop_signs are for GENERATED pictures only. Film grain, period colour, softness, interlacing, scratches and \
compression in REAL archival material are properties of old film, never AI slop: leave slop_signs empty for REAL \
and CODED shots.
- WHAT THE COMPONENT IS. The shot says what each part of the frame is for. Judge it for that job: a decorative \
paper prop is not meant to be read; a ghosted element may be a deliberate pre-reveal.
- CHROME. A small chapter tag (top-left), the channel bug (bottom-right), a credit line for licensed pictures and \
the burned-in captions are deliberate on every shot; they are not leftovers or UI overlays."""


class BeatReview(BaseModel):
    relevance: int = Field(description="0-10: how well the picture illustrates this exact line")
    contradiction: str = Field(description="the specific mismatch between screen and narration (quote both); "
                                           "empty string if they agree")
    contradicts: bool = Field(description="true only if `contradiction` names a real mismatch")
    legibility: int = Field(description="0-10: can the text that matters be read on a phone")
    aesthetic: int = Field(description="0-10: composition and finish against a top explainer channel")
    slop_signs: list[str] = Field(description="visible AI-generation artefacts; empty if none")
    issues: list[str] = Field(description="other concrete problems, most important first (max 3)")
    fix: str = Field(description="one concrete fix")


def beat_frames(video: Path, beats: list[dict], fps: int, root: Path, width: int = 768) -> dict[str, list[Path]]:
    """2 frames for short beats (< 1.5 s), else 3, at 25/55/85% of the beat; JPEGs under root/frames.
    Frames are written once per render and reused (named by frame index, in a folder keyed on the video
    file's size and modification time, so a re-render into the same QC folder is never judged from the
    previous cut's stale frames)."""
    import hashlib

    import cv2
    st = Path(video).stat()
    tag = hashlib.sha1(f"{Path(video).resolve()}|{st.st_size}|{st.st_mtime_ns}".encode()).hexdigest()[:10]
    root = Path(root) / "frames" / tag
    root.mkdir(parents=True, exist_ok=True)
    plan, want = {}, set()
    for b in beats:
        n = b["duration_frames"]
        qs = (0.3, 0.75) if n < 1.5 * fps else (0.25, 0.55, 0.85)
        idx = [b["start_frame"] + int(n * q) for q in qs]
        plan[b["id"]] = idx
        want |= {i for i in idx if not (root / f"f{i:06d}.jpg").exists()}

    def keep(i, img):
        h, w = img.shape[:2]
        cv2.imwrite(str(root / f"f{i:06d}.jpg"), cv2.resize(img, (width, int(width * h / w)), interpolation=cv2.INTER_AREA),
                    [cv2.IMWRITE_JPEG_QUALITY, 85])
        return True

    if want:
        grab(video, want, keep)
    return {bid: [root / f"f{i:06d}.jpg" for i in idx if (root / f"f{i:06d}.jpg").exists()] for bid, idx in plan.items()}


def spoken_between(words: list[tuple[str, float, float]], a: float, b: float) -> str:
    return " ".join(w for w, s, e in words if (s + e) / 2 >= a and (s + e) / 2 < b)


# What each component is for, so the reviewer judges it for its job (the doc quote's paper prop is a texture,
# not text to read; the diagram recurs by design and changes state).
COMPONENT_MEANING = {
    "doc_quote": "a Stage document quote: the passage RETYPESET in large serif type (left) with the key phrase "
                 "highlighted, and a small photo of the real filing page (right) as a decorative paper prop. The "
                 "paper prop is a texture and is NOT meant to be read; judge legibility on the retypeset quote only",
    "hero_number": "a hero figure card: one big number or word on the orange field (accent tone) or the navy stage "
                   "(ink tone), with a small pill and a sub-line",
    "money_pipe": "the episode's evolving mechanism diagram (coded vector drawing); it recurs through the video in "
                  "different states, and each shot should change or punch in on something",
    "spine_diagram": "the episode's evolving mechanism diagram (coded vector drawing); it recurs through the video in "
                     "different states, and each shot should change or punch in on something",
    "photo_prop": "a real photograph shown as a printed photo object on the stage (mat, shadow, slight tilt), with a "
                  "title and a date pill",
    "portrait_frame": "a real portrait in a frame on the stage, with name and role",
    "portrait_roster": "a row of real portraits with names",
    "name_wall": "a wall of names set as type",
    "illustration_plate": "a generated illustration plate in the house style, with a slow depth-parallax push",
    "bar_chart": "a coded data chart", "comparison": "a coded two-value comparison", "timeline": "a coded timeline",
    "title_card": "the title / end card",
}


def provenance_of(beat: dict, sidecar: dict | None) -> str:
    from .variety import classify, provenance
    move, _ = classify(beat, sidecar)
    return provenance(beat, move, sidecar)


def describe(beat: dict, sidecar: dict | None) -> str:
    prov = provenance_of(beat, sidecar).upper()
    credit = f"; on-screen credit '{beat['credit']}'" if beat.get("credit") else ""
    g = beat.get("graphic") or {}
    if g:
        comp = g.get("component")
        props = {k: v for k, v in (g.get("props") or {}).items() if k in (
            "title", "kicker", "label", "value", "bars", "left", "right", "verdict", "steps", "events", "text",
            "highlight", "pill", "sub", "state", "focus", "name", "role", "subtitle")}
        meaning = COMPONENT_MEANING.get(comp, f"coded graphic '{comp}'")
        return (f"PROVENANCE {prov}. {meaning} (component '{comp}', props {json.dumps(props)[:500]}){credit}")
    side = sidecar or {}
    kind = side.get("kind") or beat.get("kind")
    what = {"wan": "AI-generated video clip", "still": "AI-generated still with a camera move", "evidence":
            "real document (filing / investor slide) with highlights", "print": "archive print(s)"}.get(kind, kind)
    if prov == "REAL" and kind in ("video", None):
        what = ("REAL licensed footage (archival or stock film): grain, period colour and softness are the film's, "
                "not generation artefacts")
    extra = f"; source '{side.get('src')}'" if side.get("src") else ""
    marks = side.get("marks")
    if marks:
        extra += f"; highlighted phrases {[m[0] for m in marks]}"
    return f"PROVENANCE {prov}. {what}{extra}{credit}"


def cache_key(model: str, images: list[Path], prompt: str) -> str:
    h = hashlib.sha256()
    for part in (PROMPT_VERSION, model, SYSTEM, prompt):
        h.update(part.encode())
        h.update(b"\0")
    for im in images:
        h.update(Path(im).read_bytes())
    return h.hexdigest()[:32]


def review_beats(plan: dict, video: Path, words: list[tuple[str, float, float]], *, script: str = "",
                 sidecars: dict | None = None, root: Path, llm=None, model: str | None = None,
                 workers: int = 6, only: set[str] | None = None, log=None) -> dict[str, dict]:
    """beat id -> {"review": BeatReview dict, "t": start s, "frames": [...], "line": narration, "cached": bool}
    or {"error": "..."}. Uses the disk cache under root/vision_cache."""
    from ..llm import LLMBudgetExceeded, make_llm
    say = log or (lambda *_: None)
    model = model or os.environ.get("STUDIO_VISION_QC_MODEL", DEFAULT_MODEL)
    fps = plan["fps"]
    beats = [b for b in plan["beats"] if only is None or b["id"] in only]
    frames = beat_frames(video, beats, fps, root)
    cache = Path(root) / "vision_cache"
    cache.mkdir(parents=True, exist_ok=True)
    llm = llm or make_llm()
    sidecars = sidecars or {}
    total = plan["duration_frames"] / fps

    def one(b):
        a, e = b["start_frame"] / fps, (b["start_frame"] + b["duration_frames"]) / fps
        line = spoken_between(words, a, e) or "(no narration over this shot)"
        before = spoken_between(words, max(0, a - 6), a)
        after = spoken_between(words, e, min(total, e + 4))
        prompt = (f"Shot '{b['id']}' at {a:.1f}-{e:.1f}s ({e - a:.1f}s on screen) of a {total:.0f}s video.\n"
                  f"What it is: {describe(b, sidecars.get(b['id']))}\n"
                  f"Narration DURING this shot: \"{line}\"\n"
                  f"Just before: \"...{before[-200:]}\"\nJust after: \"{after[:160]}...\"\n"
                  + (f"\nFull script for context:\n{script[:4000]}\n" if script else "")
                  + "\nReview this shot from its frames.")
        ims = frames.get(b["id"]) or []
        if not ims:
            return b["id"], {"error": "no frames", "t": a}
        key = cache_key(model, ims, prompt)
        f = cache / f"{b['id']}-{key}.json"
        base = {"t": round(a, 2), "end": round(e, 2), "frames": [str(p) for p in ims], "line": line,
                "provenance": provenance_of(b, sidecars.get(b["id"]))}
        if f.exists():
            try:
                return b["id"], {**base, "review": BeatReview.model_validate_json(f.read_text()).model_dump(), "cached": True}
            except ValueError:
                pass
        try:
            r = llm.structured(system=SYSTEM, prompt=prompt, schema=BeatReview, agent="qc.vision", model=model,
                               effort="low", images=ims, video_id=plan.get("video_id"))
        except LLMBudgetExceeded as err:
            return b["id"], {**base, "error": f"budget: {err}"}
        except Exception as err:  # one failed beat must not sink the report
            return b["id"], {**base, "error": f"{type(err).__name__}: {str(err)[:200]}"}
        f.write_text(r.model_dump_json())
        say(f"reviewed {b['id']}")
        return b["id"], {**base, "review": r.model_dump(), "cached": False}

    with ThreadPoolExecutor(workers) as ex:
        return dict(ex.map(one, beats))


def vision_findings(reviews: dict[str, dict]) -> list[Finding]:
    """One finding per beat that has a problem, worst first. A contradiction is critical; fit <= 3, visible
    slop, or legibility/look <= 3 are major; fit, legibility or look <= 5 are minor."""
    out = []
    for bid, r in reviews.items():
        v = r.get("review")
        if not v:
            continue
        probs = []
        if v["contradicts"] and v["contradiction"]:
            probs.append(("vision_contradiction", "critical", v["contradiction"]))
        if v["relevance"] <= 5:
            probs.append(("vision_relevance", "major" if v["relevance"] <= 3 else "minor",
                          f"fits the line {v['relevance']}/10 (\"{r['line'][:90]}\")"))
        if v["slop_signs"] and r.get("provenance", "generated") == "generated":  # slop is a generated-asset check
            probs.append(("vision_slop", "major", "; ".join(v["slop_signs"][:2])))
        if v["legibility"] <= 5:
            probs.append(("vision_legibility", "major" if v["legibility"] <= 3 else "minor", f"legibility {v['legibility']}/10"))
        if v["aesthetic"] <= 5:
            probs.append(("vision_aesthetic", "major" if v["aesthetic"] <= 3 else "minor", f"look {v['aesthetic']}/10"))
        if not probs:
            continue
        probs.sort(key=lambda p: SEVERITY_RANK[p[1]])
        check, sev = probs[0][0], probs[0][1]
        detail = f"{bid}: " + "; ".join(p[2] for p in probs)
        if v["issues"]:
            detail += f". {v['issues'][0]}"
        out.append(Finding(check, r["t"], detail, v["fix"], sev, bid,
                           {k: v[k] for k in ("relevance", "legibility", "aesthetic")} | {"line": r["line"]}))
    return sorted(out, key=lambda f: (SEVERITY_RANK.get(f.severity, 3), f.at))


def beat_score(v: dict) -> float:
    """0 (bad) - 10 (good) summary for ranking beats."""
    s = (v["relevance"] + v["legibility"] + v["aesthetic"]) / 3
    return round(s - (4 if v["contradicts"] else 0) - min(3, len(v["slop_signs"])), 2)


# ------------------------------------------------------------------------------------- sequence pass (60 s windows)

SEQUENCE_SYSTEM = """You are the picture editor of a premium documentary channel (Wendover, Vox, Johnny Harris). You \
see a contact sheet: the settled frame of every shot in one minute of a video, in order, numbered, with its time. \
Judge ONLY the sequence, not single frames: would a viewer feel this minute is a slideshow? Do the shots repeat one \
template (same layout, same ground, same kind of picture) without new meaning? Is there real footage or a real \
picture, a change of ground, a change of scale? The same template is fine when its MEANING changes (an evolving \
diagram in a new state); it is a problem when it is the same thing again. Be strict and specific."""


class SequenceReview(BaseModel):
    distinct_looks: int = Field(description="how many visually distinct kinds of shot the minute has")
    slideshow_risk: int = Field(description="0-10: 10 = this minute reads as a slideshow of one template")
    repeats: list[str] = Field(description="shot numbers that repeat an earlier shot's template with no new meaning, "
                                           "each with a few words why (max 4)")
    monotony: str = Field(description="one sentence on what makes the minute monotonous; empty if it is not")
    fix: str = Field(description="one concrete change for this minute (what to cut to, where)")


def window_sheet(plan: dict, video: Path, a: float, b: float, root: Path, max_tiles: int = 12,
                 tile_w: int = 384) -> Path | None:
    """A numbered contact sheet of the settled frames of the beats overlapping [a, b) (at most max_tiles)."""
    import cv2
    import numpy as np

    from .pixel_qc import settled_time
    fps = plan["fps"]
    beats = [x for x in sorted(plan["beats"], key=lambda x: x["start_frame"])
             if x["start_frame"] / fps < b and (x["start_frame"] + x["duration_frames"]) / fps > a]
    if not beats:
        return None
    if len(beats) > max_tiles:
        idx = np.linspace(0, len(beats) - 1, max_tiles).round().astype(int)
        beats = [beats[i] for i in sorted(set(idx))]
    frames = {int(round(settled_time(x, fps) * fps)): x for x in beats}
    got = grab(video, list(frames), lambda i, im: cv2.resize(im, (tile_w, int(tile_w * im.shape[0] / im.shape[1])),
                                                             interpolation=cv2.INTER_AREA))
    tiles = []
    for k, (f, x) in enumerate(sorted(frames.items())):
        im = got.get(f)
        if im is None:
            continue
        im = im.copy()
        label = f"{k + 1}  {int(f / fps // 60)}:{int(f / fps % 60):02d}"
        cv2.rectangle(im, (0, 0), (150, 30), (0, 0, 0), -1)
        cv2.putText(im, label, (6, 22), cv2.FONT_HERSHEY_SIMPLEX, 0.65, (255, 255, 255), 2, cv2.LINE_AA)
        tiles.append(im)
    if not tiles:
        return None
    cols = 4
    th, tw = tiles[0].shape[:2]
    rows = (len(tiles) + cols - 1) // cols
    sheet = np.zeros((rows * th, cols * tw, 3), np.uint8)
    for k, im in enumerate(tiles):
        r, c = divmod(k, cols)
        sheet[r * th:(r + 1) * th, c * tw:c * tw + im.shape[1]] = im[:th]
    out = Path(root) / "sequence" / f"w{int(a):04d}.jpg"
    out.parent.mkdir(parents=True, exist_ok=True)
    cv2.imwrite(str(out), sheet, [cv2.IMWRITE_JPEG_QUALITY, 82])
    return out


def review_windows(plan: dict, video: Path, words: list[tuple[str, float, float]], *, root: Path, llm=None,
                   model: str | None = None, window: float = 60.0, only: list[int] | None = None,
                   log=None) -> dict[int, dict]:
    """window start (s) -> {"review": SequenceReview dict, "sheet", "cached"} or {"error"}: one call per window
    (cached on disk like the per-beat pass). `only` limits the pass to some window starts (a cheap spot check)."""
    from ..llm import LLMBudgetExceeded, make_llm
    say = log or (lambda *_: None)
    model = model or os.environ.get("STUDIO_VISION_QC_MODEL", DEFAULT_MODEL)
    total = plan["duration_frames"] / plan["fps"]
    cache = Path(root) / "vision_cache"
    cache.mkdir(parents=True, exist_ok=True)
    llm = llm or make_llm()
    out = {}
    starts = [int(x) for x in range(0, int(total), int(window))]
    for a in starts:
        if only is not None and a not in only:
            continue
        b = min(total, a + window)
        sheet = window_sheet(plan, video, a, b, root)
        if sheet is None:
            continue
        line = spoken_between(words, a, b)
        prompt = (f"Minute {a / 60:.0f} ({a:.0f}-{b:.0f}s) of a {total:.0f}s finance documentary. Narration in this "
                  f"window: \"{line[:900]}\"\nReview the sequence on the sheet.")
        key = hashlib.sha256((PROMPT_VERSION + model + SEQUENCE_SYSTEM + prompt).encode() + sheet.read_bytes()).hexdigest()[:32]
        f = cache / f"seq{a:04d}-{key}.json"
        base = {"t": float(a), "end": float(b), "sheet": str(sheet)}
        if f.exists():
            try:
                out[a] = {**base, "review": SequenceReview.model_validate_json(f.read_text()).model_dump(), "cached": True}
                continue
            except ValueError:
                pass
        try:
            r = llm.structured(system=SEQUENCE_SYSTEM, prompt=prompt, schema=SequenceReview, agent="qc.vision.sequence",
                               model=model, effort="low", images=[sheet], video_id=plan.get("video_id"))
        except LLMBudgetExceeded as err:
            out[a] = {**base, "error": f"budget: {err}"}
            break
        except Exception as err:  # one failed window must not sink the report
            out[a] = {**base, "error": f"{type(err).__name__}: {str(err)[:200]}"}
            continue
        f.write_text(r.model_dump_json())
        say(f"reviewed window {a}s")
        out[a] = {**base, "review": r.model_dump(), "cached": False}
    return out


def sequence_findings(windows: dict[int, dict], risk_major: int = 7, risk_minor: int = 5) -> list[Finding]:
    out = []
    for a, r in sorted(windows.items()):
        v = r.get("review")
        if not v or v["slideshow_risk"] < risk_minor:
            continue
        sev = "major" if v["slideshow_risk"] >= risk_major else "minor"
        detail = (f"{int(a // 60)}:{int(a % 60):02d}-{int(r['end'] // 60)}:{int(r['end'] % 60):02d}: slideshow risk "
                  f"{v['slideshow_risk']}/10, {v['distinct_looks']} distinct looks. {v['monotony']}"
                  + (f" Repeats: {'; '.join(v['repeats'][:3])}" if v["repeats"] else ""))
        out.append(Finding("vision_sequence", float(a), detail, v["fix"], sev, data={"sheet": r.get("sheet")}))
    return out
