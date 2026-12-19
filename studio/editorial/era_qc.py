"""era_mismatch: a placed picture whose own era evidence contradicts the film's era (free; metadata and pixels).

A film set in 1963 must not show a 2016 digital photo of a soybean field, a colourised street, or a 1978 trading floor
full of screens. Sourcing's gate (studio/sourcing/era.py) refuses most of them; this check re-reads, for every picture
the render plan actually places, the evidence that came with it (the sourcing manifest: date, title, categories,
the years its need accepted) and the year the plan prints beside it (a photo_prop's `pill`), so a picture that got
through an older gate, a hand pin, a plates merge or a manifest edit is still caught before anyone watches.

Severity by confidence:
- critical: a modern marker in the metadata (a digital photograph, colourised, a replica) for a pre-digital film;
  or a year more than `FAR` years outside the film's window; or a year on screen (the pill) that far out.
- major: a capture year outside the window by up to `FAR` years (a 1974 colour aerial under a 1963 story).
- minor: no capture year at all and the pixels are saturated colour (likely a modern digital frame) in a film set
  before colour was common; and a dated asset whose year the pill does not show (nothing on screen contradicts).

The window is the one the picture's own need accepted (manifest `era_window`, written by sourcing since this check
was added); for an older manifest it is the film's era (manifest `era`, or the story's set-piece years) with
`DEFAULT_BACK` years before and `DEFAULT_FWD` after. Pixel cue: mean chroma of a 256 px copy; a B/W or sepia print
measures ~0.0-0.03, an early colour transparency 0.06-0.3, a modern digital frame 0.14-0.3; colour alone is never
enough (a 1963 Kodachrome of oil tanks is period-correct), it only grades an UNDATED picture.

`era_findings(plan, public_dir, manifest_rows, film_era)` returns cut_qc Findings (check "era_mismatch");
`era_findings_for_run(plan_json, public_dir, run_dir)` finds the manifest and the film's era in a run folder.
"""
from __future__ import annotations

import json
import re
from pathlib import Path

from ..sourcing import era as ERA
from ..sourcing.models import MediaKind, SourceCandidate
from .cut_qc import Finding

CHECK = "era_mismatch"
FAR = 10            # years beyond the window that make a year mismatch critical
DEFAULT_BACK = 25   # an older manifest carries no window: the widest one sourcing grants (a timeless subject)
DEFAULT_FWD = 8     # ... and the period-texture slack after the era
COLOUR_CHROMA = 0.07  # mean chroma above this: a colour picture (B/W prints and sepia measure under 0.04)
COLOUR_COMMON = 1965  # a film set before this year rarely has colour period pictures: an undated colour frame is suspect
IMG = re.compile(r"\.(?:jpe?g|png|webp)$", re.I)
PILL_YEAR = re.compile(r"^\s*(?:c\.\s*|ca\.\s*)?(1[89]\d\d|20[0-3]\d)s?\s*$")
HASH_TAIL = re.compile(r"_([0-9a-f]{6})$")


def _key(name: str) -> str:
    """The manifest file a placed copy came from: its stem without a planner number prefix ("photos/01_x.jpg" and
    "prints/01_x.jpg" are "x"); the sourcing hash tail when there is one."""
    stem = Path(name).stem
    m = HASH_TAIL.search(stem)
    if m:
        return m.group(1)
    return re.sub(r"^\d+_", "", stem)


def _placed(plan: dict) -> list[dict]:
    """[{beat, at, src, pill}] for every raster picture a beat shows (its src, its graphic's src, a backdrop)."""
    fps = plan.get("fps", 30)
    out = []
    for b in plan.get("beats", []):
        props = (b.get("graphic") or {}).get("props") or {}
        srcs = [b.get("src"), props.get("src"), (b.get("backdrop") or {}).get("src") if isinstance(b.get("backdrop"), dict) else None]
        for s in dict.fromkeys(x for x in srcs if isinstance(x, str) and IMG.search(x)):
            out.append({"beat": b.get("id", ""), "at": round(b.get("start_frame", 0) / fps, 2), "src": s,
                        "pill": str(props.get("pill") or "") if s == props.get("src") else ""})
    return out


def _candidate(row: dict) -> SourceCandidate:
    return SourceCandidate(provider=row.get("provider") or "", provider_id=str(row.get("provider_id") or ""),
                           kind=MediaKind.photo, title=row.get("title") or "", description=row.get("description") or "",
                           tags=list(row.get("tags") or []), page_url=row.get("source_url") or "",
                           date=row.get("date"), extra={"date_is_upload": True} if row.get("date_is_upload") else {})


def chroma(path: Path) -> float | None:
    """Mean chroma (max - min channel, 0..1) of a 256 px copy; None when the file can't be read."""
    try:
        import numpy as np
        from PIL import Image
        with Image.open(path) as im:
            a = np.asarray(im.convert("RGB").resize((256, 256)), dtype=np.float32) / 255.0
        return float((a.max(axis=2) - a.min(axis=2)).mean())
    except Exception:  # noqa: BLE001 - a pixel cue is advisory
        return None


def assess(row: dict, film_era: tuple[int, int] | None, *, pill: str = "", colour: float | None = None) -> tuple[str, str] | None:
    """(severity, detail) when `row`'s era evidence contradicts the film's, else None."""
    era = tuple(row["era"]) if row.get("era") else film_era
    if not era:
        return None
    lo, hi = tuple(row["era_window"]) if row.get("era_window") else (era[0] - DEFAULT_BACK, era[1] + DEFAULT_FWD)
    c = _candidate(row)
    title = (row.get("title") or row.get("file") or "")[:70]
    mark = ERA.modern_marker(c)
    if mark == "digital photograph" and era[1] < ERA.DIGITAL_FROM:
        return "critical", f"'{title}' is a digital photograph (its archive says so) in a film set in {era[0]}-{era[1]}"
    if mark in ("colorized", "replica"):
        return "critical", f"'{title}' is {'colourised' if mark == 'colorized' else 'a replica or re-enactment'}: not a {era[0]} picture"
    y = ERA.capture_year(c)
    if y is None and isinstance(row.get("year"), int):
        y = row["year"]
    m = PILL_YEAR.match(pill or "")
    shown = int(m.group(1)) if m else None
    if shown is not None and not lo <= shown <= hi:
        sev = "critical" if shown > hi + FAR or shown < lo - FAR else "major"
        return sev, f"'{title}' is captioned {shown} on screen in a film set in {era[0]}-{era[1]} (accepted {lo}-{hi})"
    if y is not None and not lo <= y <= hi:
        sev = "critical" if y > hi + FAR or y < lo - FAR else "major"
        return sev, f"'{title}' dates from {y} by its own metadata; the film is set in {era[0]}-{era[1]} (accepted {lo}-{hi})"
    if y is None and colour is not None and colour >= COLOUR_CHROMA and era[1] < COLOUR_COMMON:
        return "minor", (f"'{title}' has no capture date and is a saturated colour picture (chroma {colour:.2f}) in a "
                         f"film set in {era[0]}-{era[1]}: check it is not a modern photo")
    return None


def era_findings(plan: dict, public_dir: Path | None, rows: list[dict], film_era: tuple[int, int] | None) -> list[Finding]:
    """One Finding per placed picture (first beat that shows it) whose era evidence contradicts the film's."""
    by_key: dict[str, dict] = {}
    for r in rows:
        if r.get("file"):
            by_key.setdefault(_key(r["file"]), r)
    out: list[Finding] = []
    seen: set[str] = set()
    for p in _placed(plan):
        k = _key(p["src"])
        row = by_key.get(k)
        if row is None or (k in seen and not p["pill"]):
            continue
        col = chroma(Path(public_dir) / p["src"]) if public_dir else None
        got = assess(row, film_era, pill=p["pill"], colour=col)
        if not got or (k in seen and got[0] != "critical"):
            continue
        seen.add(k)
        sev, detail = got
        out.append(Finding(CHECK, p["at"], detail,
                           "replace the picture with a dated period one (or a type card); sourcing's era gate "
                           "(studio/sourcing/era.py) should have refused it", sev, p["beat"],
                           data={"src": p["src"], "year": row.get("year"), "provider": row.get("provider"),
                                 "provider_id": row.get("provider_id"), "chroma": None if col is None else round(col, 3)}))
    return out


def film_era_of_run(run_dir: Path, rows: list[dict]) -> tuple[int, int] | None:
    """The film's era: the manifest's own (sourcing writes `era` on each row), else the story's set-piece years."""
    eras = [tuple(r["era"]) for r in rows if r.get("era")]
    if eras:
        return min(e[0] for e in eras), max(e[1] for e in eras)
    try:
        from ..sourcing.needs_from_story import story_era
        out = json.loads((Path(run_dir) / "stages" / "story" / "output.json").read_text())
        directed = Path(out["output"]["directed"]["path"])
        if not directed.is_absolute():
            directed = Path(run_dir) / directed
        arch = json.loads((directed.parent / "architecture.json").read_text())
        return story_era(arch.get("architecture", arch))
    except Exception:  # noqa: BLE001 - no story, no era: the check says nothing
        return None


def manifest_rows(run_dir: Path) -> list[dict]:
    """The picture metadata a run's plan drew on: the plates' merged manifest when there is one, else sourcing's."""
    rows: list[dict] = []
    for p in (Path(run_dir) / "stages" / "plates" / "work" / "manifest.json",
              Path(run_dir) / "stages" / "sourcing" / "work" / "real" / "manifest.json"):
        if p.is_file():
            try:
                rows += [r for r in json.loads(p.read_text()) if isinstance(r, dict)]
            except ValueError:
                continue
    return rows


def era_findings_for_run(plan_json: Path, public_dir: Path | None, run_dir: Path,
                         film_era: tuple[int, int] | None = None) -> list[Finding]:
    rows = manifest_rows(run_dir)
    if not rows:
        return []
    era = film_era or film_era_of_run(run_dir, rows)
    return era_findings(json.loads(Path(plan_json).read_text()), public_dir, rows, era)
