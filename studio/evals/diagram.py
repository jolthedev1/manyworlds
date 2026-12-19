"""Diagram suite: the layout rules (studio/schemas/diagram_layout.py) and the story compiler (studio/diagram_story.py)
on frozen diagrams.

Cases (inputs under fixtures/evals/diagram/):

- `forever_scale_hand`: the hand-built ep02 Forever Scale spec (the 9/10 reference). Every hard rule must stay
  clean on it; fill and type margins are tracked so a rule or layout-model change that shrinks it shows up.
- `forever_scale_story`: the same diagram written as a DiagramStory and compiled by code (`validate_story`, the
  path a drafted story takes). Problems left after compiling, the hard rules and the beat sheet's figures, and how
  close the compiled drawing's fill comes to the hand-built one.
- `money_pipe_subset`: ep01's money-pipe subset spec, a second, smaller drawing.
- `ep02_spine_sync`: ep02's 51 spine shots (spec, props, syncs and the narration's words): does the drawing move on
  its words (studio.diagrams sync), as the planner timed it and with named_lands' land syncs.
- `money_pipe`: ep01's 32 Money Pipe shots (props, syncs and the narration's words around them) through the same
  rules (studio/schemas/diagram_geometry.py: its analytic MoneyPipe.tsx mirror): the parts the frame cuts or puts
  under the film's chrome, the parts the kit's camera fade has to hide, lines from nowhere, and the sync audit; as
  the plan froze its cameras (`frozen`) and with the cameras today's planner gives them (`replanned`).

Metrics per case: hard layout issues (all kinds, and per kind), soft notes (density, blank shapes), figures the beat
sheet says that the drawing never shows, the smallest wide-view fill, the smallest type margin (rendered px over the
rule's minimum: < 1 fails the rule) and the state / element counts.
"""
from __future__ import annotations

import json
from collections import Counter
from pathlib import Path

from .core import FIXTURES, Case, Metric

DIR = FIXTURES / "diagram"
KINDS = ("small", "cut", "fill", "collide", "spill", "own_path", "covers", "accent", "overlap", "through", "lost", "band",
         "compose", "tag", "enter")


def measure(spec) -> dict:
    """Continuous numbers behind the hard rules: the smallest wide-view fill and the smallest type margin."""
    from ..schemas.diagram_layout import (DRAW, MIN_KEY_PX, MIN_TEXT_PX, _compiled, _expand, camera_of, composition,
                                          content_box, layout, to_screen)
    cs = _compiled(spec)
    fills, margins, holes, quads = [], [], [], []
    safe = (DRAW[2] - DRAW[0]) * (DRAW[3] - DRAW[1])  # the drawing area (above the captions), as the fill rule measures
    for s in cs.states:
        name, f = camera_of(cs, s)
        placed = layout(cs, s.name)
        for p in placed.values():
            if p.muted or p.faint or p.covered:
                continue
            scr = to_screen(p.box, f)
            if scr[2] < 0 or scr[0] > 1920 or scr[3] < 0 or scr[1] > 1080:
                continue
            for w in p.words:
                margins.append(w.px * p.gscale * f[2] / (MIN_KEY_PX if w.key else MIN_TEXT_PX))
        if name.startswith("fit_") or name == "all":
            box = content_box(placed, _expand(cs, cs.subject) if cs.subject else None)
            if box:
                b = to_screen(box, f)
                fills.append((b[2] - b[0]) * (b[3] - b[1]) / safe)
            c = composition(placed, f)
            holes.append(c.hole)
            quads.append(c.quad)
    return {"fill_min": min(fills) if fills else 0.0, "type_margin_min": min(margins) if margins else 0.0,
            "hole_max": max(holes) if holes else 1.0, "quad_min": min(quads) if quads else 0.0,
            "states": len(cs.states), "elements": len(cs.elements)}


def spec_metrics(spec, figures: dict | None = None, extra: list[str] | None = None) -> list[Metric]:
    from ..schemas.diagram import check_spec
    from ..schemas.diagram_layout import blank_notes, density_notes, figure_notes, layout_issues
    iss = layout_issues(spec)
    kinds = Counter(i.kind for i in iss)
    m = measure(spec)
    out = [Metric("hard_issues", len(iss), "lower", 0, "; ".join(i.msg[:80] for i in iss[:4]))]
    out += [Metric(f"hard.{k}", kinds.get(k, 0), "lower", 0) for k in KINDS]
    out += [Metric("spec_errors", len(check_spec(spec)), "lower", 0),
            Metric("soft_notes", len(density_notes(spec)) + len(blank_notes(spec)), "lower", 0),
            Metric("fill_min", m["fill_min"], "higher", 0.02),
            Metric("type_margin_min", m["type_margin_min"], "higher", 0.03),
            Metric("hole_max", m["hole_max"], "lower", 0.03, "the largest empty rectangle of any wide view (share)"),
            Metric("quad_min", m["quad_min"], "higher", 0.03, "the emptiest quarter of any wide view (drawn share)"),
            Metric("states", m["states"], "equal", 0),
            Metric("elements", m["elements"], "equal", 0)]
    if figures is not None:
        out.append(Metric("figures_missing", len(figure_notes(spec, figures)), "lower", 0))
    if extra is not None:
        out.append(Metric("compile_problems", len(extra), "lower", 0, "; ".join(x[:80] for x in extra[:4])))
    return out


def _figures() -> dict:
    return json.loads((DIR / "ep02_figures.json").read_text())


def case_hand(path: Path | None = None) -> Case:
    from ..schemas.diagram import DiagramSpec
    spec = DiagramSpec.model_validate(json.loads(Path(path or DIR / "forever_scale.diagram.json").read_text()))
    return Case("forever_scale_hand", spec_metrics(spec, _figures()))


def case_story(path: Path | None = None) -> Case:
    from ..diagrams import validate_story
    figs = _figures()
    spec, problems = validate_story(json.loads(Path(path or DIR / "forever_scale.story.json").read_text()), figs)
    if spec is None:
        return Case("forever_scale_story", [Metric("compiled", 0, "higher", 0, "; ".join(problems[:3]))])
    out = [Metric("compiled", 1, "higher", 0)] + spec_metrics(spec, figs, problems)
    from ..schemas.diagram import DiagramSpec
    hand = measure(DiagramSpec.model_validate(json.loads((DIR / "forever_scale.diagram.json").read_text())))
    mine = next(m.value for m in out if m.name == "fill_min")
    out.append(Metric("fill_gap_to_hand", abs(mine - hand["fill_min"]), "lower", 0.03,
                      "how far the compiled drawing's fill sits from the hand-built reference"))
    return Case("forever_scale_story", out)


def case_money_pipe() -> Case:
    from ..schemas.diagram import DiagramSpec
    spec = DiagramSpec.model_validate(json.loads((DIR / "money_pipe_subset.diagram.json").read_text()))
    return Case("money_pipe_subset", spec_metrics(spec))


def sync_metrics(rows: list, prefix: str, fps: int = 30) -> list[Metric]:
    """The sync audit's numbers (diagram_layout.sync_rows): how far after its word a named change lands (p90), and
    how many changes land before their word (spoilers), past it, with no word seconds after the cut, on another
    part's word, or past their shot / too fast to follow."""
    named = sorted(r.gap_land for r in rows if r.word is not None and r.word >= 0 and r.gap_land is not None)
    p90 = named[min(len(named) - 1, int(0.9 * len(named)))] if named else 0.0
    n = Counter(r.verdict for r in rows)
    return [Metric(f"{prefix}.named_land_p90_s", p90, "lower", 0.05, "seconds from a named change's word to its landing"),
            Metric(f"{prefix}.spoilers", n["early"], "lower", 0, "changes landing before their word"),
            Metric(f"{prefix}.late", n["late"], "lower", 0, "changes landing over 0.4 s after their word"),
            Metric(f"{prefix}.unnamed_late", n["unnamed"], "lower", 0, "changes no word names, seconds after the cut"),
            Metric(f"{prefix}.wrong_word", n["wrong_word"] + n["together"], "lower", 0),
            Metric(f"{prefix}.pacing", n["slow"] + n["fast"], "lower", 0, "changes past their shot or too fast"),
            Metric(f"{prefix}.named", len(named), "higher", 2, "changes the words name")]


def case_spine_sync() -> Case:
    """ep02's 51 spine shots as the planner timed them (`planned`), and with the land syncs named_lands adds (`named`),
    through the sync audit: SpineDiagram.tsx's timing (mirrored by shot_events) against the narration's words."""
    from ..diagrams import plan_name_lands, plan_sync
    d = json.loads((DIR / "ep02_spine_shots.json").read_text())
    fps = int(d["meta"]["fps"])
    plan = {"fps": fps, "captions": [{"words": [{"text": t, "start_frame": f} for t, f in d["words"]]}],
            "beats": [{"id": s["id"], "start_frame": s["start_frame"], "duration_frames": s["duration_frames"],
                       "graphic": {"component": "spine_diagram", "props": {**s["props"], "spec": d["spec"]}},
                       "sync": s["sync"]} for s in d["shots"]]}
    out = sync_metrics(plan_sync(plan), "planned", fps)
    plan_name_lands(plan)
    return Case("ep02_spine_sync", out + sync_metrics(plan_sync(plan), "named", fps))


def pipe_metrics(shots: list[dict], prefix: str, fps: int = 30) -> list[Metric]:
    """The shared rules on Money Pipe shots (diagram_geometry.pipe_audit), each counted once per (shot, part): what
    the viewer sees cut by the frame or under the caption band, the chapter tag or the brand mark (with the kit's
    camera fade); what the cameras alone would cut or put there (without it); the parts the fade hides (a camera
    that carries a part past an edge: the part vanishes); lines from nowhere; and the sync audit."""
    from ..schemas.diagram_geometry import pipe_audit
    seen = pipe_audit(shots, fps, True)
    cams = pipe_audit(shots, fps, False)

    def n(audit, *rules):
        return len({(s, i) for r, s, _f, i, _w in audit["geo"] if r in rules})

    def which(audit, *rules):
        return ", ".join(sorted({f"{s} {i}" for r, s, _f, i, _w in audit["geo"] if r in rules}))[:160]
    faded = sorted({(s, i) for s, _f, i in seen["faded"]})
    return [Metric(f"{prefix}.cut", n(seen, "cut", "lit_cut"), "lower", 0, which(seen, "cut", "lit_cut")),
            Metric(f"{prefix}.zone", n(seen, "zone"), "lower", 0, which(seen, "zone")),
            Metric(f"{prefix}.cam_cut", n(cams, "cut", "lit_cut"), "lower", 0, "the cameras alone, without the kit's fade"),
            Metric(f"{prefix}.cam_zone", n(cams, "zone"), "lower", 0, "the cameras alone, without the kit's fade"),
            Metric(f"{prefix}.faded", len(faded), "lower", 0, ", ".join(f"{s} {i}" for s, i in faded)[:160]),
            Metric(f"{prefix}.line_from_off", n(seen, "line_from_off"), "lower", 0, which(seen, "line_from_off"))]


def case_pipe(path: Path | None = None) -> Case:
    """ep01's Money Pipe shots through the shared rules (pipe_metrics) and the sync audit, on the plan's own cameras
    (`frozen`) and on today's planner's (`replanned`). Frozen red (2026-12-19): these are current failures to drive
    down, not a target. With MoneyPipe.tsx before kit round 13 (no camera fade, the morph starting on its word) the
    same shots read cut 15, zone 34, line_from_off 11, late 8, p90 0.47 s; after it, zone 3, faded 50, late 1."""
    from ..schemas.diagram_geometry import MOTION_FRAMES, pipe_audit, replan_pipe_cams
    d = json.loads(Path(path or DIR / "ep01_pipe_shots.json").read_text())
    fps = int(d["meta"]["fps"])
    words = [(t, int(f)) for t, f in d["words"]]
    shots = []
    for s in d["shots"]:
        t0, n = int(s["start_frame"]), int(s["duration_frames"])
        kind = s.get("transition_in") or "hard_cut"
        arr = 0 if kind == "hard_cut" else int(s.get("transition_frames") or MOTION_FRAMES.get(kind, 0))
        cam = s.get("camera") or {}
        scale = float(cam.get("end_scale") or 1.0) if cam.get("move") in ("push_in", "pull_out") else float(cam.get("start_scale") or 1.0)
        shots.append({"id": s["id"], "props": s["props"], "sync": s["sync"], "dur": n, "arr": arr, "beat_scale": scale,
                      "words": [(t, f - t0) for t, f in words if t0 - 3 * fps <= f < t0 + n]})
    out = sync_metrics(pipe_audit(shots, fps)["rows"], "sync", fps)
    out += pipe_metrics(shots, "frozen", fps) + pipe_metrics(replan_pipe_cams(shots), "replanned", fps)
    return Case("money_pipe", out)


def run(*, spec: Path | None = None, story: Path | None = None, cases: set[str] | None = None) -> list[Case]:
    """`spec` / `story`: score another Forever Scale spec or story in place of the frozen ones."""
    want = cases or {"forever_scale_hand", "forever_scale_story", "money_pipe_subset", "ep02_spine_sync", "money_pipe"}
    out = []
    if "forever_scale_hand" in want:
        out.append(case_hand(spec))
    if "forever_scale_story" in want:
        out.append(case_story(story))
    if "money_pipe_subset" in want:
        out.append(case_money_pipe())
    if "ep02_spine_sync" in want:
        out.append(case_spine_sync())
    if "money_pipe" in want:
        out.append(case_pipe())
    return out
