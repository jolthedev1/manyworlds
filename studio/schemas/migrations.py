"""Schema migrations. Artifacts on disk are never rewritten (their sha256 is in the store);
they are upgraded in memory on read, one version step at a time.

1.0 -> 1.1 (shot_list, render_plan): every new field is optional with a neutral default, so
the step only stamps the version. Old shot lists render exactly as before: no backdrops, no
sync points, pause cuts, normal energy; old render plans get the default texture layer.

1.1 -> 1.2 (shot_list): beats gain source_class / source_reason / needs_review; the class is
inferred from the shot type, so nothing about an old video changes.

1.2 -> 1.3 (shot_list): optional editorial layer: a video-level story context, per-beat editorial
notes (purposes, media role, subject, relation, why) and asset fields for what sourced media
depicts and which part of a clip is used. All optional; nothing about an old video changes.

1.1 -> 1.2 (render_plan): optional caption preset and editorial emphasis events (styled type for a
key number or reveal). An old plan has none and renders exactly as before.

1.2 -> 1.3 (render_plan): an optional per-beat `callback` flag (a deliberate callback the shot planner
chose; the variety lint does not count its text as a repeat). An old plan has none and renders as before.

1.0 -> 1.1 (directed_script): lines gain the story engine's optional per-sentence direction (sentence id,
display twin, fact ids, role, visual, audio, loop events). All optional; an old script reads exactly as before.
"""

from __future__ import annotations

from typing import Callable

CURRENT = {"shot_list": "1.3", "render_plan": "1.3", "directed_script": "1.1"}


def _shot_list_1_0_to_1_1(d: dict) -> dict:
    d = dict(d)
    d["schema_version"] = "1.1"
    return d


def _shot_list_1_1_to_1_2(d: dict) -> dict:
    """1.2 adds a planned source class per beat; it is inferred from the shot type on load."""
    d = dict(d)
    d["schema_version"] = "1.2"
    return d


def _shot_list_1_2_to_1_3(d: dict) -> dict:
    """1.3 adds the optional editorial layer; old lists simply have none."""
    d = dict(d)
    d["schema_version"] = "1.3"
    return d


def _render_plan_1_0_to_1_1(d: dict) -> dict:
    d = dict(d)
    d["schema_version"] = "1.1"
    return d


def _render_plan_1_1_to_1_2(d: dict) -> dict:
    d = dict(d)
    d["schema_version"] = "1.2"
    return d


def _render_plan_1_2_to_1_3(d: dict) -> dict:
    """1.3 adds the optional per-beat `callback` flag; an old plan has none and renders exactly as before."""
    d = dict(d)
    d["schema_version"] = "1.3"
    return d


def _directed_script_1_0_to_1_1(d: dict) -> dict:
    d = dict(d)
    d["schema_version"] = "1.1"
    return d


STEPS: dict[tuple[str, str], tuple[str, Callable[[dict], dict]]] = {
    ("shot_list", "1.0"): ("1.1", _shot_list_1_0_to_1_1),
    ("shot_list", "1.1"): ("1.2", _shot_list_1_1_to_1_2),
    ("shot_list", "1.2"): ("1.3", _shot_list_1_2_to_1_3),
    ("render_plan", "1.0"): ("1.1", _render_plan_1_0_to_1_1),
    ("render_plan", "1.1"): ("1.2", _render_plan_1_1_to_1_2),
    ("render_plan", "1.2"): ("1.3", _render_plan_1_2_to_1_3),
    ("directed_script", "1.0"): ("1.1", _directed_script_1_0_to_1_1),
}


def migrate(kind: str, data: dict) -> dict:
    if kind not in CURRENT:
        return data
    v = data.get("schema_version", "1.0")
    while v != CURRENT[kind]:
        if (kind, v) not in STEPS:
            raise ValueError(f"no migration for {kind} {v}")
        v, step = STEPS[(kind, v)]
        data = step(data)
    return data
