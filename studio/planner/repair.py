"""QC send-backs as search constraints: how the shot planner answers a finding routed to it.

A QC finding the orchestrator sends back to `shots` (studio/run/pipeline.py CHECK_OWNER) arrives in `ctx.issues`
as a `SendBack` (check, beat id, time, message). The planner cannot "fix" a finding by itself; it can only choose
differently. So each finding becomes one or more concrete constraints on the unit(s) it is about, derived ONCE from
the plan QC actually saw (the stage's previous ShotPlan), saved in the stage's work dir and applied to every later
attempt (a second finding in a later round does not re-derive the first one against the already repaired plan):

| finding                                          | constraint on the unit(s)                                   |
|--------------------------------------------------|-------------------------------------------------------------|
| too_short (a shot shorter than its kind's read) | ban the shot's move and picture; a hold floor: the new shot |
|                                                  | must be readable in the unit (its kind's read minimum fits)  |
| darkspace (occupancy under the floor)            | ban the component; an occupancy floor above the old shot's  |
| static_hold / change_cadence (static)            | ban the move; the new shot must change inside its hold      |
|                                                  | (a sync, a designed camera move or moving footage)          |
| monotony_window / variety_window / variety_share | the stretch's named (else dominant) family is banned on     |
| / sameness* (monotony, variety)                  | every other unit of it: a different family is forced         |
| variety_gap (no real picture / footage)          | a real picture (footage) on the stretch's longest shot      |
| number_sync / term_sync / figure_spoiler (sync)  | ban the move; a unit that says a figure must show one       |
| legibility / skinny_bars / graphic_fill /        | ban the component (another drawing, or a picture)           |
| empty_graphic / blank_entry                      |                                                             |
| asset_reuse / visual_reuse / motion_artifacts    | ban the picture (or clip) at that unit                       |
| era_mismatch (a picture from another era)        | ban the picture at every unit of the film                    |
| template_repetition / back_to_back               | ban the component at that unit                               |
| anything else with a beat or a time              | ban the move and the picture at that unit                    |

The search treats a broken repair constraint as a hard constraint ("repair"); when nothing else fits a unit it is
relaxed in the search's defined order (Planner.RELAX_ORDER) and reported, never a crash.
"""
from __future__ import annotations

import hashlib
import json
import re
from dataclasses import asdict, dataclass, field
from pathlib import Path

from ..editorial.cut_qc import READ_MIN, props_numbers
from .model import Unit
from .moves import Cand, changes

# An ordinal estimate of how much of the picture area a candidate fills once settled (the darkspace check measures
# the real number; the planner only needs "fuller than the shot QC flagged"). Full-bleed pictures and footage fill
# the frame; a drawing with a photo or plate behind it most of it; text-led cards least.
FILL_KIND = {"image": 1.0, "video": 1.0}
FILL_MEDIA = {"photo": 0.7, "plate": 0.9, "thumb": 0.45}
FILL_COMPONENT = {"illustration_plate": 0.9, "photo_prop": 0.6, "portrait_frame": 0.5, "portrait_roster": 0.5,
                  "name_wall": 0.5, "money_pipe": 0.5, "spine_diagram": 0.5, "bar_chart": 0.45, "scale_chart": 0.45,
                  "unit_grid": 0.45, "running_ledger": 0.4, "comparison": 0.4, "timeline": 0.4, "doc_quote": 0.4,
                  "hero_number": 0.2, "big_number": 0.2, "title_card": 0.15, "text_card": 0.15}
FILL_DEFAULT = 0.35

WINDOW_CHECKS = {"monotony_window": "monotony_window_s", "variety_gap": "window_s", "variety_window": "window_s",
                 "variety_share": "share_window_s", "sameness": None, "sameness_window": None, "sameness_cuts": None,
                 "sameness_cut": None, "sameness_designed": None, "ground_monopoly": None}
COMPONENT_CHECKS = {"darkspace", "legibility", "skinny_bars", "graphic_fill", "empty_graphic", "blank_entry",
                    "template_repetition", "back_to_back", "type_floor", "layout_probe", "caption_collision"}
PICTURE_CHECKS = {"asset_reuse", "visual_reuse", "motion_artifacts", "era_mismatch"}
FILM_WIDE_PICTURE_CHECKS = {"era_mismatch"}
STATIC_CHECKS = {"static_hold", "change_cadence", "diagram_no_change", "document_hold", "hold_cap"}
SYNC_CHECKS = {"number_sync", "term_sync", "figure_spoiler"}


def read_kind(c: Cand) -> str:
    """The editorial kind cut_qc reads the realised beat as (studio/editorial/cut_qc.py editorial_kind)."""
    if c.kind == "graphic":
        return "graphic"
    if c.kind == "image":
        t = (c.media or {}).get("type")
        return "evidence" if t == "page" else "print" if t == "print" else "still"
    return "footage"


def read_min(c: Cand) -> float:
    return READ_MIN.get(read_kind(c), 0.0)


def fill(c: Cand) -> float:
    if c.kind in FILL_KIND:
        return FILL_KIND[c.kind]
    m = (c.media or {}).get("type")
    if m in FILL_MEDIA:
        return FILL_MEDIA[m]
    return FILL_COMPONENT.get(c.component or "", FILL_DEFAULT)


def _fill_of_shot(s: dict) -> float:
    return fill(Cand(s.get("move", ""), s.get("family", ""), s.get("kind", "graphic"), s.get("component"),
                     s.get("props") or {}, s.get("asset"), [], 0.0, "", media=s.get("media") or {}))


@dataclass
class UnitRepair:
    """The constraints one finding puts on one unit."""
    unit: str
    check: str
    why: str
    ban_moves: list[str] = field(default_factory=list)
    ban_assets: list[str] = field(default_factory=list)
    ban_components: list[str] = field(default_factory=list)
    ban_families: list[str] = field(default_factory=list)
    max_read_s: float | None = None      # the hold floor: the new shot's kind must read within the unit
    min_fill: float | None = None        # the occupancy floor (ordinal, see FILL_*)
    needs_change: bool = False           # the new shot must change inside its hold
    needs_figure: bool = False           # the unit says a figure: the new shot must show one
    needs_real: bool = False             # a real picture (photo, portrait, footage) at this unit
    needs_moving: bool = False           # real moving footage at this unit

    def broken(self, c: Cand, u: Unit, R: dict) -> list[str]:
        bad = []
        if c.move in self.ban_moves:
            bad.append(f"move {c.move}")
        if c.asset and c.asset in self.ban_assets:
            bad.append(f"picture {c.asset}")
        if (c.component or c.kind) in self.ban_components:
            bad.append(f"component {c.component or c.kind}")
        if c.family in self.ban_families:
            bad.append(f"family {c.family}")
        if self.max_read_s is not None and read_min(c) > self.max_read_s + 1e-6:
            bad.append(f"a {read_kind(c)} needs {read_min(c):.1f}s (the unit holds {self.max_read_s:.1f}s)")
        if self.min_fill is not None and fill(c) < self.min_fill - 1e-6:
            bad.append(f"fills ~{fill(c):.0%} (floor {self.min_fill:.0%})")
        if self.needs_change and not (c.moving or c.designed or len(changes(c, u, R)) > 1):
            bad.append("no change inside the hold")
        if self.needs_figure and not (c.figure is not None or props_numbers(c.props or {})):
            bad.append("shows no figure")
        if self.needs_real and not c.real:
            bad.append("not a real picture")
        if self.needs_moving and not c.moving:
            bad.append("not moving footage")
        return bad


def issue_key(i) -> str:
    d = i.model_dump(mode="json") if hasattr(i, "model_dump") else dict(i)
    return hashlib.sha256(json.dumps({k: d.get(k) for k in ("check", "beat_id", "at_seconds", "message")},
                                     sort_keys=True).encode()).hexdigest()[:16]


def _unit_at(units: list[Unit], t: float | None) -> Unit | None:
    if t is None:
        return None
    return next((u for u in units if u.start - 1e-6 <= t < u.end), units[-1] if units and t >= units[-1].end else None)


def derive(issue, units: list[Unit], previous: list[dict], R: dict) -> list[UnitRepair]:
    """The constraints for one finding, from the plan QC saw (`previous`: its shots as dicts, may be empty)."""
    check = issue.check
    by_unit = {s.get("unit") or s.get("id"): s for s in previous}
    by_id = {u.id: u for u in units}
    msg = (issue.message or "")[:160]
    why = f"QC {check}: {msg}"

    if check in WINDOW_CHECKS:
        return _window(issue, units, previous, R, why)

    u = by_id.get(issue.beat_id or "") or _unit_at(units, issue.at_seconds)
    if u is None:
        return []
    old = by_unit.get(u.id) or {}
    move, asset, comp = old.get("move"), old.get("asset"), old.get("component") or old.get("kind")
    r = UnitRepair(u.id, check, why)
    if check == "too_short":
        # the picture was fine, its treatment was not: another move, one whose kind reads within the unit
        r.ban_moves = [move] if move else []
        r.max_read_s = round(u.dur, 2)
    elif check in PICTURE_CHECKS:
        r.ban_assets = [asset] if asset else []
        if not asset and move:
            r.ban_moves = [move]
    elif check == "darkspace" or check in {"graphic_fill", "empty_graphic", "blank_entry"}:
        r.ban_components = [comp] if comp else []
        if old:
            r.min_fill = round(min(1.0, _fill_of_shot(old) + 0.05), 2)
    elif check in COMPONENT_CHECKS:
        r.ban_components = [comp] if comp else []
    elif check in STATIC_CHECKS:
        r.ban_moves = [move] if move else []
        r.needs_change = True
    elif check in SYNC_CHECKS:
        r.ban_moves = [move] if move else []
        r.needs_figure = check == "number_sync" and bool(u.intent.figures)
    else:
        r.ban_moves = [move] if move else []
        r.ban_assets = [asset] if asset else []
    if check in FILM_WIDE_PICTURE_CHECKS and r.ban_assets:
        # a picture from another era is wrong wherever it lands: banned at every unit, not only where QC saw it
        return [r] + [UnitRepair(o.id, check, why, ban_assets=list(r.ban_assets)) for o in units if o.id != u.id]
    if not (r.ban_moves or r.ban_assets or r.ban_components or r.ban_families or r.max_read_s is not None
            or r.min_fill is not None or r.needs_change or r.needs_figure or r.needs_real or r.needs_moving):
        return []
    return [r]


_SPAN = re.compile(r"(\d+):(\d\d)\s*-\s*(\d+):(\d\d)")
_FAMILY = re.compile(r":\s*([a-z_]+) fills up to")


def _window(issue, units: list[Unit], previous: list[dict], R: dict, why: str) -> list[UnitRepair]:
    """A window-level finding: the stretch it names (the message's m:ss-m:ss, else the check's window from its
    time). A gap (no real picture / footage) asks for one on the stretch's longest shot without; otherwise a
    different family is forced on every other unit of the family the finding names (else the stretch's dominant
    one)."""
    B = R.get("budgets", {})
    P = R.get("pixels", {})
    m = _SPAN.search(issue.message or "")
    if m:
        a, b = int(m[1]) * 60 + int(m[2]), int(m[3]) * 60 + int(m[4])
    else:
        key = WINDOW_CHECKS.get(issue.check)
        a = float(issue.at_seconds or 0.0)
        b = a + (float(P.get(key) or B.get(key) or 60.0) if key else 30.0)
    shots = [s for s in previous if s.get("id") != "end" and s.get("end", 0) > a and s.get("start", 0) < b]
    if not shots:
        return []
    if issue.check == "variety_gap":
        moving = "footage" in (issue.message or "")
        lack = [s for s in shots if s.get("kind") != "video"] if moving else \
            [s for s in shots if s.get("kind") not in ("image", "video") and not (s.get("media") or {}).get("asset")]
        if not lack:
            return []
        s = max(lack, key=lambda x: (x["end"] - x["start"], x["id"]))
        return [UnitRepair(s.get("unit") or s["id"], issue.check, why, needs_real=not moving, needs_moving=moving)]
    secs: dict[str, float] = {}
    for s in shots:
        secs[s.get("family", "")] = secs.get(s.get("family", ""), 0.0) + min(s["end"], b) - max(s["start"], a)
    named = _FAMILY.search(issue.message or "")
    fam = named[1] if named and named[1] in secs else max(secs, key=lambda f: (secs[f], f))
    mine = [s for s in shots if s.get("family") == fam]
    pick = mine[1::2] or mine[:1]
    out = []
    for s in pick:
        r = UnitRepair(s.get("unit") or s["id"], issue.check, why + f" (the stretch leans on {fam})",
                       ban_families=[fam])
        if issue.check == "monotony_window" and s.get("move"):
            r.ban_moves = [s["move"]]
        out.append(r)
    return out


class Repairs:
    """Every repair constraint on the plan, by unit index; `broken(u, c)` is the search's hard check."""

    def __init__(self, items: list[UnitRepair], units: list[Unit], R: dict):
        self.items = items
        self.R = R
        idx = {u.id: u.idx for u in units}
        self.by_idx: dict[int, list[UnitRepair]] = {}
        for r in items:
            if r.unit in idx:
                self.by_idx.setdefault(idx[r.unit], []).append(r)

    def __bool__(self) -> bool:
        return bool(self.items)

    def broken(self, u: Unit, c: Cand) -> list[str]:
        out = []
        for r in self.by_idx.get(u.idx, []):
            out += [f"{r.check}: {b}" for b in r.broken(c, u, self.R)]
        return out

    def note(self, u: Unit) -> str:
        rs = self.by_idx.get(u.idx, [])
        return "; ".join(dict.fromkeys(f"repairs QC {r.check}" for r in rs))

    def summary(self) -> list[dict]:
        return [asdict(r) for r in self.items]


def from_issues(issues, units: list[Unit], R: dict, *, previous: list[dict] | None = None,
                store: Path | None = None) -> Repairs:
    """The constraints for `issues`. With `store` (a JSON file in the stage's work dir) each finding is derived once,
    against the plan QC saw when it first arrived, and reused on every later attempt."""
    saved: dict = {}
    if store is not None and Path(store).exists():
        try:
            saved = json.loads(Path(store).read_text())
        except ValueError:
            saved = {}
    items: list[UnitRepair] = []
    out: dict = {}
    for i in issues or []:
        k = issue_key(i)
        if k in saved:
            rs = [UnitRepair(**d) for d in saved[k]]
        else:
            rs = derive(i, units, previous or [], R)
        out[k] = [asdict(r) for r in rs]
        items += rs
    if store is not None:
        Path(store).write_text(json.dumps(out, indent=1))
    return Repairs(items, units, R)


__all__ = ["UnitRepair", "Repairs", "from_issues", "derive", "read_kind", "read_min", "fill", "issue_key"]
