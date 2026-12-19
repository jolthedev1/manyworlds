"""Rank candidates for one beat.

1. Technical prefilter on the preview: unreadable, too small, portrait, blurry, watermark,
   near-duplicate of a shot already in this video -> out (with the reason, for the report).
2. Score each survivor 0-1 on: intent (matches the words and the SHOW cue), era/place, channel
   style, technical quality, variety vs the video's other shots.
   - With an LLM: Claude vision looks at the previews (one call per beat) and also flags a
     visible watermark/logo or the wrong real entity (a hard reject).
   - Without: metadata match + measured pixels. Honest but weaker: it can't see whether a
     photo of "an engine" is an engine.
3. total = weighted sum; video gets a small bonus (real motion beats a still with a camera move).
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from pathlib import Path

import cv2
import numpy as np

from .era import DIGITAL_FROM, modern_marker
from .library import dhash_img, hamming_hex
from .models import CandidateScore, MediaKind, QuerySet, RankBatch, SourceCandidate
from .queries import content_words, era_of
from .watermark import detect as detect_watermark

WEIGHTS = {"intent": 0.40, "era_place": 0.15, "style": 0.10, "quality": 0.20, "variety": 0.15}
VIDEO_BONUS = 0.05
MIN_INTENT = 0.45  # a sharp, pretty, off-topic picture never wins on quality alone (real runs: good picks 0.6+, wrong ones <=0.35)
MIN_INTENT_HEURISTIC = 0.5  # without eyes on the picture, ask for a much clearer metadata match
MIN_ERA_VISION = 0.35  # the judge sees the wrong era (a WWII bomber for a 2020 hangar beat): the pixels' anachronism gate
DESC_WEIGHT = 0.4


@dataclass
class Ranked:
    candidate: SourceCandidate
    preview: Path | None
    score: CandidateScore | None = None
    total: float = 0.0
    rejected: str | None = None
    tech: dict = field(default_factory=dict)


PHOTO_MIN_WIDTH = 1000  # stills run framed or under a camera move; 1024px is the norm for LOC scans and
                        # Flickr photos via Openverse, and editorial channels use real photos at that size
VIDEO_MIN_WIDTH = 1280
FRAMED_MIN_HEIGHT = 900  # a portrait or square photo fills 86% of a 1080 frame's height
MIN_JUDGEABLE_PREVIEW = 320  # narrower previews (Internet Archive video thumbnails are 180px) skip the blur test
NEUTRAL_SHARPNESS = 200.0


def min_width_for(c: SourceCandidate) -> int:
    kind = str(c.kind.value if hasattr(c.kind, "value") else c.kind)
    return PHOTO_MIN_WIDTH if kind == "photo" else VIDEO_MIN_WIDTH


def technical(c: SourceCandidate, preview: Path | None, used_hashes: list[str], *, min_width: int | None = None) -> tuple[dict, str | None]:
    from ..editorial.framing import needs_framing
    min_width = min_width or min_width_for(c)
    framed = c.kind == MediaKind.photo and needs_framing(c.width, c.height)
    if framed:  # shown whole on a blurred plate (editorial.framing): it needs height, not width
        if c.height < FRAMED_MIN_HEIGHT:
            return {}, f"too small ({c.height}px tall, framed)"
    elif c.width and c.width < min_width:
        return {}, f"too small ({c.width}px wide)"
    if c.width and c.height and c.height > c.width and c.kind != MediaKind.photo:
        return {}, "portrait"
    if preview is None:
        return {}, "no preview"
    img = cv2.imread(str(preview))
    if img is None:
        return {}, "preview unreadable"
    g = cv2.cvtColor(cv2.resize(img, (512, max(64, int(img.shape[0] * 512 / img.shape[1])))), cv2.COLOR_BGR2GRAY)
    sharp = float(cv2.Laplacian(g, cv2.CV_64F).var())
    hsv = cv2.cvtColor(img, cv2.COLOR_BGR2HSV)
    tech = {"sharpness": round(sharp, 1), "luma": round(float(g.mean()) / 255, 3),
            "contrast": round(float(g.std()) / 128, 3), "saturation": round(float(hsv[..., 1].mean()) / 255, 3),
            "dhash": dhash_img(img)}
    if img.shape[1] < MIN_JUDGEABLE_PREVIEW:  # a 180px thumbnail upscaled always looks soft: can't judge blur
        tech["sharpness"] = NEUTRAL_SHARPNESS
        tech["sharpness_unjudged"] = True
    elif sharp < 25:
        return tech, "blurry preview"
    wm = detect_watermark(img)
    tech["watermark"] = {"tiled": wm.tiled, "stamped": wm.stamped}
    if wm.flagged:
        return tech, f"watermark ({wm.where})"
    near = min((hamming_hex(tech["dhash"], h) for h in used_hashes), default=64)
    tech["nearest_used_bits"] = near
    if near <= 6:
        return tech, "duplicate of a shot already in this video"
    return tech, None


def _stem(w: str) -> str:
    return re.sub(r"(ing|es|s)$", "", w)


# Where a grade wants source pictures to sit before grading: (luma, contrast, saturation), each 0-1.
# A picture far from the target needs a heavy grade, which looks worse than a picture already near it.
GRADE_TARGETS = {
    "teal-amber": (0.38, 0.50, 0.35), "low-key": (0.32, 0.50, 0.30), "noir": (0.30, 0.55, 0.08),
    "mono": (0.45, 0.45, 0.05), "neutral": (0.50, 0.40, 0.35), "natural": (0.50, 0.40, 0.40),
    "warm": (0.48, 0.40, 0.45), "high-key": (0.64, 0.32, 0.35), "bright": (0.62, 0.35, 0.45),
    "pastel": (0.66, 0.28, 0.25), "vivid": (0.52, 0.45, 0.60),
}


def grade_target(grade: str) -> tuple[float, float, float]:
    g = (grade or "").lower()
    for name, t in GRADE_TARGETS.items():
        if name in g:
            return t
    return GRADE_TARGETS["neutral"]


def style_fit(tech: dict, grade: str) -> float:
    """How close a picture already sits to the channel's grade (1 = no work needed)."""
    tl, tc, ts = grade_target(grade)
    luma, contrast, sat = tech.get("luma", tl), tech.get("contrast", tc), tech.get("saturation", ts)
    d = abs(luma - tl) * 1.6 * 0.5 + max(0.0, tc - contrast) / max(tc, 1e-3) * 0.3 + abs(sat - ts) * 1.2 * 0.2
    return float(np.clip(1 - d, 0, 1))


def heuristic_score(i: int, c: SourceCandidate, tech: dict, qs: QuerySet, beat_text: str, grade: str) -> CandidateScore:
    # Words in the title and tags count fully. Words found only in a long description count for
    # less: archive captions mention everything, and a keyword buried in one isn't the picture.
    head = {_stem(w) for w in content_words(" ".join([c.title, " ".join(c.tags)]))}
    body = {_stem(w) for w in content_words(c.description)}
    cover = []
    for q in qs.queries + qs.stock_queries:  # a stock clip is matched on the plain words it was found by
        qw = {_stem(w) for w in content_words(q)}
        if qw:
            cover.append(sum(1.0 if w in head else DESC_WEIGHT if w in body else 0.0 for w in qw) / len(qw))
    beat_w = {_stem(w) for w in content_words(beat_text)}
    beat_hit = sum(1.0 if w in head else DESC_WEIGHT if w in body else 0.0 for w in beat_w)
    intent = 0.75 * max(cover, default=0.0) + 0.25 * min(1.0, beat_hit / max(1, min(len(beat_w), 8)))
    era = qs.era or era_of(beat_text)
    cy = re.search(r"(1[89]\d\d|20[0-3]\d)", c.date or "")
    if era and cy:
        e = int(era[:4]) + (5 if era.endswith("s") else 0)
        era_place = float(np.clip(1 - abs(int(cy.group(1)) - e) / 20, 0, 1))
    else:
        era_place = 0.6 if era else 0.75
    if qs.place and qs.place in c.text().lower():
        era_place = min(1.0, era_place + 0.15)
    style = style_fit(tech, grade)
    w = c.width or 0
    res = 1.0 if w >= 1920 else 0.8 if w >= 1600 else 0.6 if w >= 1280 else 0.4 if w else 0.6
    quality = float(np.clip(res * 0.6 + np.clip(tech.get("sharpness", 0) / 400, 0, 1) * 0.4, 0, 1))
    variety = float(np.clip((tech.get("nearest_used_bits", 64) - 6) / 20, 0, 1))
    return CandidateScore(index=i, intent=round(min(1.0, intent), 3), era_place=round(era_place, 3),
                          style=round(style, 3), quality=round(quality, 3), variety=round(variety, 3),
                          why="metadata + pixels (no vision model)")


RANK_PROMPT = """You pick B-roll for one beat of a {channel} documentary. Score each numbered preview 0-1:
- intent: does it show what the narrator is saying and the SHOW cue? (concrete match, not vibes)
- era_place: right era and place for the beat (e.g. no modern jets in a 1970s beat){era}
- style: fits the channel look: {style}
- quality: sharp, well exposed, no compression damage, usable full-screen at 1080p. Documentary B-roll
  must look like real camera footage: score obvious composites, photo-manipulations, pasted-in objects,
  digital art, 3D renders, heavy HDR and fake skies below 0.3 on quality (unless the beat asks for an illustration)
- variety: different from the shots already used (described below)
Flag watermark_or_logo only for an OVERLAY: a watermark, stock-site stamp, broadcaster or channel bug,
burned-in caption or lower third added on top of the picture. Logos that are part of the real scene
(aircraft livery, shop signs, products, the subject's own branding) are NOT overlays: they are often
exactly what the beat needs. Flag wrong_entity if what is VISIBLE clearly shows a different real company,
place or person than the words name (e.g. another airline's livery dominates the frame). For contextual
shots a representative scene of the same kind (another desert storage yard, another trading floor) is
normal documentary practice: flag it only when visible branding or a recognisable landmark contradicts
the words, never from the title alone. Be strict: a generic
photo that merely shares a keyword should score low on intent.

Beat {id}: "{words}"
Must show: {must} (media role: {role}). authentic_evidence: score intent high only if the named real
subject itself is visibly shown (its livery, building, product, people); contextual: the right kind of
real-world scene for the story's era ({story_era}) and place, no anachronisms; illustrative: the idea.
Intent: {intent}
SHOW: {cue}
Already used in this video: {used}
Candidates (index: provider, title, date):
{listing}

Return exactly {n} scores, one for EVERY candidate (indexes 0 to {last}), including the weak ones:
a candidate you skip cannot be used."""


def vision_scores(llm, rows: list[Ranked], *, beat, qs: QuerySet, bible, used_titles: list[str], video_id: str | None) -> list[CandidateScore]:
    listing = "\n".join(f"{i}: {r.candidate.provider}, {r.candidate.title[:90]!r}, {r.candidate.date or 'n.d.'}"
                        f"{' (video)' if r.candidate.kind == MediaKind.video else ''}" for i, r in enumerate(rows))
    prompt = RANK_PROMPT.format(channel=bible.niche if hasattr(bible, "niche") else bible.id,
                                era=f" (beat era: {qs.era})" if qs.era else "",
                                style=bible.visual_style.image_prompt[:200], id=beat.id, words=beat.text,
                                intent=beat.intent, cue=beat.visual_cue or "-",
                                used="; ".join(used_titles[-12:]) or "nothing yet", listing=listing,
                                must=(", ".join(qs.must_show[:2]) + ": " if qs.must_show else "") + (" ".join(qs.subject_terms) or beat.intent),
                                role=qs.role or "contextual", story_era=qs.story_era or "unknown",
                                n=len(rows), last=len(rows) - 1)
    out = llm.structured(system="You are a documentary picture editor choosing B-roll. Judge only what you can see.",
                         prompt=prompt, schema=RankBatch, agent="sourcing.rank", video_id=video_id, effort="low",
                         images=[r.preview for r in rows])
    return [s for s in out.scores if 0 <= s.index < len(rows)]


def total(s: CandidateScore, kind: MediaKind) -> float:
    t = sum(getattr(s, k) * w for k, w in WEIGHTS.items())
    return round(t + (VIDEO_BONUS if kind == MediaKind.video else 0.0), 4)


ANACHRONISM_YEARS = 20
WRONG_ENTITY_CONTEXT_FACTOR = 0.85


def _year(text: str | None) -> int | None:
    m = re.search(r"\b(1[89]\d\d|20[0-3]\d)", text or "")
    return int(m.group(1)) if m else None


def _era_year(era: str | None) -> int | None:
    y = _year(era)
    return None if y is None else y + (5 if (era or "").endswith("s") else 0)


def editorial_gate(c: SourceCandidate, qs: QuerySet, *, vision: bool = False) -> str | None:
    """Editorial reasons a picture can't serve the beat, whatever its score.

    - authentic_evidence: it must show the named real subject. Without vision the name has to be in the
      candidate's own metadata; with vision the model judges the pixels (and flags wrong_entity).
    - the subject's head nouns must be what the picture is OF (title/tags), not words buried in a caption.
    - contextual and evidence shots must belong to the story's time: a 1937 photo is not "2020 trading floors"
      unless the beat itself is set in that past.
    """
    head = " ".join([c.title, " ".join(c.tags)]).lower()
    alltext = c.text().lower()
    if qs.role == "authentic_evidence" and qs.must_show and not vision:
        if not any(n.lower() in alltext for n in qs.must_show):
            return f"doesn't show {qs.must_show[0]} (evidence beat)"
    if qs.subject_terms and not vision and qs.role != "illustrative":
        stems = {_stem(w) for w in content_words(head)}
        if not any(_stem(t) in stems for t in qs.subject_terms):
            return f"not a picture of {' / '.join(qs.subject_terms[:3])}"
    if qs.role in ("contextual", "authentic_evidence"):
        target = _era_year(qs.era) or _era_year(qs.story_era)
        cy = _year(c.date) or _year(c.title)
        if target and cy and abs(cy - target) > ANACHRONISM_YEARS:
            return f"anachronism ({cy} for a {qs.era or qs.story_era} beat)"
        mark = modern_marker(c) if target else None  # a digital photo or a colourised print is never a past beat
        if mark and (mark != "digital photograph" or target < DIGITAL_FROM):
            return f"anachronism ({mark} for a {qs.era or qs.story_era} beat)"
    return None


def rank(rows: list[Ranked], *, beat, qs: QuerySet, bible, used_titles: list[str], llm=None,
         video_id: str | None = None, max_vision: int = 16) -> tuple[list[Ranked], str]:
    """Fill score/total/rejected; return rows best first, and the method used.

    The judge sees every preview that passed the technical checks (the agent fetches at most 14):
    seen live, a top-8 cut by tag score left the four best pictures of a beat unjudged."""
    live = [r for r in rows if r.rejected is None]
    beat_text = " ".join([beat.text, beat.visual_cue, beat.intent])
    for i, r in enumerate(live):
        r.score = heuristic_score(i, r.candidate, r.tech, qs, beat_text, bible.visual_style.grade)
        r.total = total(r.score, r.candidate.kind)
    method = "heuristic"
    if llm is not None and live:
        shortlist = sorted(live, key=lambda r: -r.total)[:max_vision]
        try:
            seen: set[int] = set()

            def apply(i: int, s: CandidateScore) -> None:
                if i in seen:  # a repeated index: keep the first verdict
                    return
                seen.add(i)
                r = shortlist[i]
                r.score = s.model_copy(update={"index": i})
                r.total = total(r.score, r.candidate.kind)
                if s.watermark_or_logo:
                    r.rejected = "watermark or overlay (vision)"
                elif s.wrong_entity:
                    if qs.role == "authentic_evidence":  # evidence must be the named subject itself
                        r.rejected = "wrong real entity (vision)"
                    else:  # a representative shot naming someone else visibly: usable, ranked lower
                        r.total = round(r.total * WRONG_ENTITY_CONTEXT_FACTOR, 4)

            for s in vision_scores(llm, shortlist, beat=beat, qs=qs, bible=bible, used_titles=used_titles, video_id=video_id):
                apply(s.index, s)
            missing = [i for i in range(len(shortlist)) if i not in seen]
            if missing and seen:  # the judge skipped some: ask once more about just those
                try:
                    for s in vision_scores(llm, [shortlist[i] for i in missing], beat=beat, qs=qs, bible=bible,
                                           used_titles=used_titles, video_id=video_id):
                        apply(missing[s.index], s)
                except Exception:  # noqa: BLE001 - the first verdicts stand; the rest stay capped below
                    pass
            if not seen:
                raise ValueError("the judge returned no usable verdicts")
            judged = {id(shortlist[i]) for i in seen}
            for r in live:  # not shown to the model, or skipped by it: can't win on metadata alone
                if id(r) not in judged:
                    r.total = min(r.total, 0.3)
            method = "vision"
        except Exception as e:  # noqa: BLE001 - a failed vision call leaves the heuristic ranking
            method = f"heuristic (vision failed: {str(e)[:80]})"
    for r in live:
        if r.rejected is None:
            r.rejected = editorial_gate(r.candidate, qs, vision=(method == "vision"))
    floor = MIN_INTENT if method == "vision" else MIN_INTENT_HEURISTIC
    for r in live:
        if r.rejected is None and r.score is not None and r.score.intent < floor:
            r.rejected = f"off-topic (intent {r.score.intent:.2f})"
        elif (r.rejected is None and r.score is not None and method == "vision"
              and qs.role in ("contextual", "authentic_evidence") and (qs.era or qs.story_era)
              and r.score.era_place < MIN_ERA_VISION):  # undated pictures slip past the metadata gate
            r.rejected = f"anachronism (vision, era {r.score.era_place:.2f})"
    ordered = sorted(rows, key=lambda r: (r.rejected is not None, -r.total))
    return ordered, method
