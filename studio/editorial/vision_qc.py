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

PROMPT_VERSION = "vqc-4"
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
- fix: one concrete, buildable change (what to show instead, or how to change the graphic)."""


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


def describe(beat: dict, sidecar: dict | None) -> str:
    g = beat.get("graphic") or {}
    if g:
        props = {k: v for k, v in (g.get("props") or {}).items() if k in ("title", "kicker", "label", "value", "bars",
                                                                         "left", "right", "verdict", "steps", "events")}
        return f"coded graphic '{g.get('component')}' with props {json.dumps(props)[:500]}"
    side = sidecar or {}
    kind = side.get("kind") or beat.get("kind")
    what = {"wan": "AI-generated video clip", "still": "AI-generated still with a camera move", "evidence":
            "real document (filing / investor slide) with highlights", "print": "archive print(s)"}.get(kind, kind)
    extra = f"; source '{side.get('src')}'" if side.get("src") else ""
    marks = side.get("marks")
    if marks:
        extra += f"; highlighted phrases {[m[0] for m in marks]}"
    if beat.get("credit"):
        extra += f"; on-screen credit '{beat['credit']}'"
    return what + extra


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
        base = {"t": round(a, 2), "end": round(e, 2), "frames": [str(p) for p in ims], "line": line}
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
        if v["slop_signs"]:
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
