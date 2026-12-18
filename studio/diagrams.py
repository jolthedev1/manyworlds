"""v2.8 Evolving diagrams in the pipeline: chain scenes of one spec, render a demo, and draft a spec from a beat sheet.

    PYTHONPATH=. python -m studio.diagrams demo SPEC.json OUT.mp4 [--sheet SHEET.jpg] [--scale 0.5]
    PYTHONPATH=. python -m studio.diagrams draft BEATS.md OUT.json [--model openai/gpt-5.5]

The spec format is studio/schemas/diagram.py; the renderer is renderer/src/kit/stage/SpineDiagram.tsx (component
`spine_diagram`). An episode's spine is data: the director (or `draft_spec`) writes a spec, and every scene that
shows the diagram is a `spine_diagram` graphic chained to the last by `from_state`.
"""
from __future__ import annotations

import argparse
import json
import subprocess
import sys
import tempfile
from pathlib import Path

from pydantic import ValidationError

from .schemas.diagram import NUM_KEYS, TEXT_KEYS, DiagramSpec, check_spec
from .schemas.graphics import validate_props

ROOT = Path(__file__).resolve().parent.parent
RENDERER = ROOT / "renderer"


class Chain:
    """Scene props for one diagram across an episode: each call opens where the last scene closed."""

    def __init__(self, spec: DiagramSpec | dict):
        self.spec = spec if isinstance(spec, DiagramSpec) else DiagramSpec.model_validate(spec)
        self.raw = self.spec.model_dump(by_alias=True, exclude_none=True)
        self.last: dict | None = None

    def scene(self, state: str, **kw) -> dict:
        p: dict = {"spec": self.raw, "state": state, **kw}
        if self.last:
            p.setdefault("from_state", self.last["state"])
            if self.last.get("focus") and "from_focus" not in p and p.get("focus") != self.last["focus"]:
                p["from_focus"] = self.last["focus"]
        self.last = {"state": state, "focus": kw.get("focus")}
        return validate_props("spine_diagram", p)


def state_seconds(spec: DiagramSpec, state: str, build: bool) -> float:
    """How long a state's change takes to play out (the last timed change, or the untimed ones in order)."""
    k = spec.state_names().index(state)
    st = spec.states[k]
    prev = None if build else spec.state_names()[k - 1] if k else None
    from .schemas.diagram import resolve
    a = resolve(spec, prev) if prev else None
    b = resolve(spec, state)
    end = 0.0
    n = 0
    for e in spec.elements:
        ch = st.set.get(e.id, {})
        moved = a is None or any(a[e.id][x] != b[e.id][x] for x in NUM_KEYS + TEXT_KEYS)
        if not moved:
            continue
        steps = max((len(str(v).split(" | ")) for kk, v in ch.items() if kk in TEXT_KEYS), default=1)
        if "at" in ch:
            t = float(ch["at"])
        elif a is not None and a[e.id]["show"] == 1 and b[e.id]["show"] == 0:
            t = 0.0  # untimed exits leave first
        else:
            t = n * (min(0.12, st.stagger) if build else st.stagger)
            n += 1
        end = max(end, t + float(ch.get("dur", 0.9)) + (steps - 1) * 1.0)
    if st.focus and st.focus_at:
        end = max(end, st.focus_at + 1.4)
    if "*" in st.set:
        end = max(end, float(st.set["*"].get("at", 0)) + float(st.set["*"].get("dur", 0.9)))
    return end


def demo_plan(spec: DiagramSpec, *, fps: int = 30, hold: float = 2.4, lead: float = 0.6):
    """A render plan that steps through every state, one chained scene each (built from nothing, then changed)."""
    from .schemas.channel import ChannelBible
    from .schemas.render_plan import RenderBeat, RenderMotion, RenderPlan, RenderSync, RenderTexture
    from .schemas.stage import StageStyle
    from .stage import render_stage
    bible = ChannelBible.model_validate_json((ROOT / "fixtures/channel_business.json").read_text())
    chain = Chain(spec)
    beats, t, marks = [], 0, []
    for i, s in enumerate(spec.states):
        build = i == 0
        secs = (0.3 if build else lead) + state_seconds(spec, s.name, build) + hold
        n = round(secs * fps)
        props = chain.scene(s.name, note=f"{s.name} · {spec.id.replace('_', ' ')}")
        sync = [] if build else [RenderSync(frame=round(lead * fps), event="land")]
        beats.append(RenderBeat(id=f"d{i + 1}", start_frame=t, duration_frames=n, kind="graphic",
                                graphic={"component": "spine_diagram", "props": props}, sync=sync))
        marks.append((s.name, t + n - 3))
        t += n
    plan = RenderPlan(schema_version="1.2", video_id=f"{spec.id}_demo", fps=fps, duration_frames=t, palette=bible.palette,
                      typography=bible.typography, beats=beats, texture=RenderTexture(), brand=bible.brand,
                      stage=render_stage(StageStyle(), [(0.0, (spec.title or spec.id)[:32])]), motion=RenderMotion())
    return plan, marks


def render_demo(spec: DiagramSpec, out: Path, *, sheet: Path | None = None, scale: float | None = None,
                extra_frames: list[int] | None = None) -> list[Path]:
    """Render the step-through MP4 and a stills sheet (the settled end of every state, plus `extra_frames`)."""
    plan, marks = demo_plan(spec)
    out = Path(out).resolve()
    out.parent.mkdir(parents=True, exist_ok=True)
    work = Path(tempfile.mkdtemp(prefix="diagram_"))
    pp = work / "plan.json"
    pp.write_text(plan.model_dump_json())
    stills: list[Path] = []
    if sheet:
        frames = sorted({f for _, f in marks} | set(extra_frames or []))
        subprocess.run(["node", "stills.mjs", str(pp), str(work), "--frames", ",".join(map(str, frames))], cwd=RENDERER, check=True)
        stills = [work / f"frame-{f:05d}.png" for f in frames]
        labels = {f: n for n, f in marks}
        contact_sheet(stills, [labels.get(f, f"f{f}") for f in frames], sheet)
    if out.suffix == ".mp4":
        cmd = ["node", "render.mjs", str(pp), str(out)] + (["--scale", str(scale)] if scale else [])
        subprocess.run(cmd, cwd=RENDERER, check=True)
    return stills


def contact_sheet(paths: list[Path], labels: list[str], out: Path, cols: int = 3, w: int = 640) -> None:
    from PIL import Image, ImageDraw
    ims = [Image.open(p).convert("RGB").resize((w, w * 9 // 16)) for p in paths]
    rows = (len(ims) + cols - 1) // cols
    h = w * 9 // 16
    sheet = Image.new("RGB", (cols * w + (cols + 1) * 8, rows * (h + 8) + 8), (8, 11, 16))
    d = ImageDraw.Draw(sheet)
    for i, (im, lab) in enumerate(zip(ims, labels)):
        x = 8 + (i % cols) * (w + 8)
        y = 8 + (i // cols) * (h + 8)
        sheet.paste(im, (x, y))
        d.rectangle([x, y, x + 64, y + 26], fill=(217, 130, 43))
        d.text((x + 8, y + 6), str(lab), fill=(14, 21, 32))
    out.parent.mkdir(parents=True, exist_ok=True)
    sheet.save(out, quality=90)


# ---------------------------------------------------------------- drafting a spec from a beat sheet

DRAFT_SYSTEM = """You design ONE evolving diagram for an explainer video: a single drawing built once and then only modified,
so the viewer learns its symbols once. You write it as a JSON spec, never code. Canvas 1920x1080 (16:9), viewed on a phone:
numbers big (counters 74-120px), labels >= 24px, few words. Cream line art on navy; ONE accent per state marks what the
sentence is about (the state's `accent`, an element id).

Primitives (element `kind`):
- beam: a balance scale (pivot x,y; length = half beam; hang = tip to pan). Its pans are anchors "<beam>:left" / "<beam>:right";
  chain points "<beam>:right_chain" (dy = distance down the chain); "<beam>:pivot". The beam TILTS BY ITSELF toward the
  heavier pan: give tokens on pans a `weight`; change weights in states to make it tip (it overshoots and settles).
  Animatable cut_left/cut_right = 1 cuts that chain: the pan falls.
- token: a shape (`glyph`: brick seat card coin chip seal lock tag box banknote plane latch dial gate plate key doc) with
  optional text/sub/label; `on` an anchor or another element (dx, dy); `drop: true` falls in; `swing: true` hangs on a string;
  `change: "flip"` flips when its text changes. Text may step: "a | b" (two changes in one state).
- container (a tank with a `level` 0..1), flow (from -> to; style pipe|dots|glyphs|arrow; `rate`, `dir` +1/-1, `width`),
  arrow, counter (big number; text or value with prefix/suffix; `change: "strike"` strikes the old figure), label
  (font caps|serif|display, font_size), gauge (dial with min/max/suffix; `value` springs), stamp (style round|rect), group
  (x, y, scale animate; elements with `parent` move with it).
Every element: id (snake_case), kind, x/y or on; `enter` (state it appears in), `exit` (state it is gone in).
States: [{"name": "S1", "what": "...", "accent": "<id>", "focus": "<foci name or all>", "set": {"<id>": {"<key>": value,
"at": seconds_after_the_word, "dur": seconds}}}]. Animatable keys: show x y value weight grey fall rate dir width level scale
rot cut_left cut_right strength lit text sub label. "*" in set applies to everything on stage (e.g. {"*": {"grey": 1}}).
Each state ADDS to the last; nothing is redrawn. Make every state change obvious without narration. foci: {"name": [x, y, zoom]}.
Return ONLY the JSON object {"id", "title", "foci", "elements", "states"}."""


def draft_spec(beats_md: str, *, llm=None, model: str | None = None, agent: str = "diagram.draft") -> tuple[DiagramSpec | None, list[str], dict]:
    """One model call: beat sheet -> a DiagramSpec. Returns (spec or None, problems, raw JSON). Problems lists the hard
    errors (the spec did not validate) or, when it did, the soft advice from check_spec."""
    from .llm import OpenRouterLLM, parse_json
    from .schemas.diagram import spec_json_schema  # noqa: F401  (the schema is described in the system prompt)
    llm = llm or OpenRouterLLM()
    body = {"model": model or "google/gemini-3.1-pro-preview", "max_tokens": 8000, "usage": {"include": True},
            "reasoning": {"effort": "low"},
            "response_format": {"type": "json_object"},
            "messages": [{"role": "system", "content": DRAFT_SYSTEM},
                         {"role": "user", "content": "Beat sheet (the diagram is described under the spine / states):\n\n" + beats_md}]}
    resp = llm._send(body) if hasattr(llm, "_send") else llm(body)
    if "error" in resp:
        raise RuntimeError(f"{agent}: {resp['error']}")
    raw = parse_json(resp["choices"][0]["message"]["content"])
    usage = resp.get("usage") or {}
    meta = {"usd": usage.get("cost"), "input_tokens": usage.get("prompt_tokens"), "output_tokens": usage.get("completion_tokens"),
            "model": body["model"]}
    return (*validate_draft(raw), meta)


def validate_draft(raw: dict) -> tuple[DiagramSpec | None, list[str]]:
    """Validate a drafted spec: (spec, advice) when it renders, (None, errors) when it does not."""
    try:
        spec = DiagramSpec.model_validate(raw)
    except ValidationError as e:
        return None, [f"{'.'.join(map(str, x['loc']))}: {x['msg']}" for x in e.errors()][:40]
    return spec, check_spec(spec)


def _main(argv: list[str]) -> int:
    ap = argparse.ArgumentParser(prog="studio.diagrams")
    sub = ap.add_subparsers(dest="cmd", required=True)
    d = sub.add_parser("demo")
    d.add_argument("spec")
    d.add_argument("out")
    d.add_argument("--sheet")
    d.add_argument("--scale", type=float)
    d.add_argument("--frames", default="")
    g = sub.add_parser("draft")
    g.add_argument("beats")
    g.add_argument("out")
    g.add_argument("--model", default="google/gemini-3.1-pro-preview")
    a = ap.parse_args(argv)
    if a.cmd == "demo":
        spec = DiagramSpec.model_validate(json.loads(Path(a.spec).read_text()))
        for n in check_spec(spec):
            print("advice:", n)
        extra = [int(x) for x in a.frames.split(",") if x]
        render_demo(spec, Path(a.out), sheet=Path(a.sheet) if a.sheet else None, scale=a.scale, extra_frames=extra)
        return 0
    spec, problems, meta = draft_spec(Path(a.beats).read_text(), model=a.model)
    print(json.dumps(meta))
    for p in problems:
        print("problem:" if spec is None else "advice:", p)
    if spec is not None:
        Path(a.out).write_text(json.dumps(spec.model_dump(by_alias=True, exclude_none=True), indent=1, ensure_ascii=False))
    return 0 if spec is not None else 1


if __name__ == "__main__":
    sys.exit(_main(sys.argv[1:]))
