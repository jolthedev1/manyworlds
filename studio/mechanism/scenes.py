"""Manim Community scenes for the mechanism kit: one Scene per template, driven by a JSON spec.

Run by `studio.mechanism.render` in a subprocess (`manim render ... scenes.py <Scene>`), with the spec
path in MW_MECH_SPEC. The background is transparent: Remotion draws the brand's page, header and
source line underneath, so a mechanism beat cannot drift from the rest of the graphics kit.

Spec: {"props": MechanismProps dict, "theme": {ink, muted, rule, surface, pen, accent_2, font, mono,
hand}, "seconds": beat length, "delay": seconds to hold before the first move}.
Every template plans its moves as (animation, weight) steps; `Timed.run` scales them so the scene
ends with a short hold exactly at the beat's end.
"""

from __future__ import annotations

import json
import os

import numpy as np
from manim import (DOWN, LEFT, RIGHT, TAU, UP, AnimationGroup, Arc, Axes, Circumscribe, Create,
                   CurvedArrow, DashedLine, Dot, FadeIn, FadeOut, GrowFromEdge, LaggedStart, MoveAlongPath,
                   Rectangle, ReplacementTransform, RoundedRectangle, Scene, Text, TransformMatchingShapes,
                   ValueTracker, VGroup, Write, always_redraw, config, linear, smooth)

for _font in filter(None, os.environ.get("MW_MECH_FONTS", "").split(os.pathsep)):
    import manimpango  # Pango does not read woff2; render.py hands us TTF copies of the brand fonts
    manimpango.register_font(_font)

SPEC = json.loads(open(os.environ["MW_MECH_SPEC"]).read()) if os.environ.get("MW_MECH_SPEC") else {}
P = SPEC.get("props", {})
T = {"ink": "#17191E", "muted": "#6E6A62", "rule": "#CFC6B4", "surface": "#F6F2EA", "pen": "#D8452B",
     "accent_2": "#3F8F7C", "font": "Libre Franklin", "mono": "DM Mono", "hand": "Patrick Hand",
     **SPEC.get("theme", {})}
HOLD = 0.9  # seconds the finished diagram stays still at the end of the beat
TOP = 1.0   # keep clear of the header Remotion draws at the top (frame units)
config.background_opacity = 0.0


def label(text, size=30, color=None, font=None, bold=False):
    kw = {"weight": "BOLD"} if bold else {}
    return Text(text, font=font or T["font"], font_size=size, color=color or T["ink"], **kw)


def pen_ring(mob, pad=0.25, seed=0):
    """A hand-drawn ellipse that overshoots its start, like a pen circling a figure."""
    rng = np.random.default_rng(seed)
    w, h = mob.width + 2 * pad, mob.height + 2 * pad
    arc = Arc(radius=1, start_angle=rng.uniform(0.6, 1.4), angle=TAU * 1.07, color=T["pen"], stroke_width=5)
    arc.stretch(w / 2, 0).stretch(h / 2, 1).rotate(rng.uniform(-0.08, 0.08)).move_to(mob)
    return arc


def pen_underline(mob):
    return Arc(radius=8, start_angle=-TAU / 4 - 0.05, angle=0.1, color=T["pen"], stroke_width=6) \
        .stretch_to_fit_width(mob.width * 1.05).next_to(mob, DOWN, buff=0.12)


class Timed(Scene):
    """Plays (animation, weight) steps so the whole scene fits the beat."""

    def run(self, steps):
        seconds = float(SPEC.get("seconds", 8.0))
        delay = min(float(SPEC.get("delay", 0.0)), seconds * 0.3)
        budget = max(1.0, seconds - delay - HOLD)
        total = sum(w for _, w in steps) or 1.0
        if delay > 0.05:
            self.wait(delay)
        for anim, w in steps:
            self.play(anim, run_time=max(1 / config.frame_rate, budget * w / total))
        self.wait(HOLD)


# ---------------------------------------------------------------- flow

def flow_columns(nodes, edges):
    """Column per node: longest path from the sources, capped so a loop cannot run away."""
    col = {n["id"]: 0 for n in nodes}
    for _ in range(len(nodes)):
        for e in edges:
            if col[e["to"]] <= col[e["from"]] and col[e["from"]] + 1 < len(nodes):
                col[e["to"]] = col[e["from"]] + 1
    return col


def flow_layout(nodes, edges, widths=None, half_width=6.4, heights=None, gap=0.55):
    """Columns by longest path from the sources, rows spread within a column at a pitch that clears
    the tallest box. Column centres leave room for the widest box so nothing touches the frame edge."""
    col = flow_columns(nodes, edges)
    ncol = max(col.values()) + 1
    span = half_width - max((widths or {}).values(), default=2.6) / 2
    pitch = max((heights or {}).values(), default=1.35) + gap
    pos = {}
    for c in range(ncol):
        ids = [n["id"] for n in nodes if col[n["id"]] == c]
        for r, i in enumerate(ids):
            x = 0 if ncol == 1 else -span + 2 * span * c / (ncol - 1)
            y = (len(ids) - 1) / 2 * pitch - r * pitch
            pos[i] = np.array([x, y - 0.6, 0])
    return pos


class Flow(Timed):
    def construct(self):
        nodes, edges = P["nodes"], P["edges"]
        boxes = {}
        for n in nodes:
            name = label(n["label"], 30, bold=True)
            parts = [name]
            if n.get("value"):
                parts.append(label(n["value"], 26, T["pen"], T["mono"]))
            text = VGroup(*parts).arrange(DOWN, buff=0.12)
            box = RoundedRectangle(corner_radius=0.14, width=max(2.4, text.width + 0.6), height=text.height + 0.5,
                                   stroke_color=T["ink"], stroke_width=3, fill_color=T["surface"], fill_opacity=1)
            boxes[n["id"]] = VGroup(box, text.move_to(box))
        col = flow_columns(nodes, edges)
        for c in set(col.values()):  # one width per column, so stacked boxes line up
            members = [boxes[k] for k in boxes if col[k] == c]
            w = max(m[0].width for m in members)
            for m in members:
                m[0].stretch_to_fit_width(w)
        pos = flow_layout(nodes, edges, {k: b.width for k, b in boxes.items()},
                          heights={k: b.height for k, b in boxes.items()})
        for k, b in boxes.items():
            b.move_to(pos[k])
        steps = [(LaggedStart(*[FadeIn(b, shift=UP * 0.2) for b in boxes.values()], lag_ratio=0.2), 1.2)]
        for i, e in enumerate(edges):
            a, b = boxes[e["from"]], boxes[e["to"]]
            d = b.get_center() - a.get_center()
            d = d / (np.linalg.norm(d) or 1)
            start, end = a[0].get_boundary_point(d) + d * 0.08, b[0].get_boundary_point(-d) - d * 0.1
            w = float(e.get("weight", 1.0))
            arrow = CurvedArrow(start, end, angle=-0.45, color=T["ink"], stroke_width=2.5 + 1.2 * w, tip_length=0.22)
            group = [Create(arrow)]
            if e.get("label"):
                mid = arrow.point_from_proportion(0.5)
                normal = np.array([-d[1], d[0], 0])
                tag = label(e["label"], 24, T["muted"], T["hand"]).move_to(mid + normal * 0.38)
                group.append(FadeIn(tag))
            steps.append((AnimationGroup(*group), 0.9))
            n_tok = 2 + min(4, round(w))
            dots = [Dot(start, radius=0.07 + 0.015 * w, color=T["pen"]) for _ in range(n_tok)]
            steps.append((LaggedStart(*[MoveAlongPath(dt, arrow, rate_func=linear) for dt in dots], lag_ratio=0.35), 1.1))
            steps.append((AnimationGroup(*[FadeOut(dt) for dt in dots]), 0.15))
        last = boxes[edges[-1]["to"]]
        steps.append((Create(pen_ring(last, seed=len(edges))), 0.6))
        self.run(steps)


# ---------------------------------------------------------------- breakdown

class Breakdown(Timed):
    def construct(self):
        parts, unit = P["parts"], P.get("unit") or ""
        total = sum(p["value"] for p in parts)
        fmt = (lambda v: f"{unit}{v:,.0f}" if float(v).is_integer() else f"{unit}{v:,.2f}")
        W, H, y = 11.0, 1.0, 0.2
        whole = Rectangle(width=W, height=H, stroke_color=T["ink"], stroke_width=3, fill_color=T["ink"],
                          fill_opacity=0.9).move_to([0, y, 0])
        title = VGroup(label(P["whole_label"], 34, bold=True), label(fmt(total), 34, T["muted"], T["mono"])) \
            .arrange(RIGHT, buff=0.35).next_to(whole, UP, buff=0.35).align_to(whole, LEFT)
        segs, tags, x = [], [], -W / 2
        gap = 0.08
        for i, p in enumerate(parts):
            w = W * p["value"] / total
            hi = p.get("highlight")
            seg = Rectangle(width=max(0.05, w - gap), height=H, stroke_width=0, fill_opacity=1,
                            fill_color=T["pen"] if hi else (T["muted"] if i % 2 else T["rule"])) \
                .move_to([x + w / 2, y, 0])
            x += w
            segs.append(seg)
            tag = VGroup(label(p["label"], 24, T["ink"], bold=hi), label(fmt(p["value"]), 24, T["pen"] if hi else T["muted"], T["mono"])) \
                .arrange(DOWN, buff=0.08, aligned_edge=LEFT)
            row = i % 2
            tag.next_to(seg, DOWN, buff=0.35 + row * 0.95).align_to(seg, LEFT)
            tags.append(tag)
        # keep the last labels inside the frame
        for tag in tags:
            if tag.get_right()[0] > 6.8:
                tag.shift(LEFT * (tag.get_right()[0] - 6.8))
        steps = [(AnimationGroup(GrowFromEdge(whole, LEFT), FadeIn(title, shift=RIGHT * 0.2)), 1.0),
                 (ReplacementTransform(whole, VGroup(*segs)), 1.0),
                 (LaggedStart(*[FadeIn(t, shift=UP * 0.15) for t in tags], lag_ratio=0.3), 1.4)]
        hi = [i for i, p in enumerate(parts) if p.get("highlight")]
        if hi:
            steps.append((Create(pen_ring(tags[hi[0]], pad=0.18, seed=hi[0])), 0.6))
        self.run(steps)


# ---------------------------------------------------------------- cycle

class Cycle(Timed):
    def construct(self):
        names = P.get("steps") or [n["label"] for n in P["nodes"]]
        n = len(names)
        rx, ry, c = 4.2, 2.3, np.array([0, -0.4, 0])
        pts = [c + np.array([rx * np.sin(TAU * i / n), ry * np.cos(TAU * i / n), 0]) for i in range(n)]
        cards = []
        for i, name in enumerate(names):
            t = label(name, 28, bold=True)
            box = RoundedRectangle(corner_radius=0.14, width=t.width + 0.6, height=t.height + 0.45, stroke_color=T["ink"],
                                   stroke_width=3, fill_color=T["surface"], fill_opacity=1)
            cards.append(VGroup(box, t.move_to(box)).move_to(pts[i]))
        arrows = []
        for i in range(n):
            a, b = cards[i], cards[(i + 1) % n]
            d = b.get_center() - a.get_center()
            d = d / np.linalg.norm(d)
            arrows.append(CurvedArrow(a[0].get_boundary_point(d), b[0].get_boundary_point(-d), angle=-0.5,
                                      color=T["ink"], stroke_width=3.5, tip_length=0.22))
        steps = [(FadeIn(cards[0], shift=UP * 0.2), 0.6)]
        for i in range(n):
            nxt = [FadeIn(cards[i + 1], shift=UP * 0.2)] if i + 1 < n else []
            steps.append((AnimationGroup(Create(arrows[i]), *nxt), 0.8))
        loop = VGroup(*arrows)
        dot = Dot(arrows[0].get_start(), radius=0.11, color=T["pen"])
        path = VGroup(*[a.copy() for a in arrows])
        steps.append((FadeIn(dot), 0.1))
        for lap in range(2):  # the flywheel speeds up
            for i, a in enumerate(path):
                steps.append((MoveAlongPath(dot, a, rate_func=linear), 0.5 / (1 + lap)))
        steps.append((Circumscribe(loop, color=T["pen"], buff=0.3), 0.6))
        self.run(steps)


# ---------------------------------------------------------------- transform

class Transform(Timed):
    def construct(self):
        lines = [label(s, 64, bold=True).move_to([0, -0.3, 0]) for s in P["steps"]]
        for ln in lines:
            if ln.width > 12.5:
                ln.scale_to_fit_width(12.5)
        steps = [(Write(lines[0]), 1.0)]
        for a, b in zip(lines, lines[1:], strict=False):
            steps.append((TransformMatchingShapes(a, b, path_arc=0.6), 1.2))
        steps.append((Create(pen_underline(lines[-1])), 0.5))
        self.run(steps)


# ---------------------------------------------------------------- curve_shift

def _line(slope, offset):
    return (lambda x: 1.5 + 0.7 * (x - offset)) if slope == "up" else (lambda x: 8.5 - 0.7 * (x - offset))


class CurveShift(Timed):
    def construct(self):
        ax = Axes(x_range=[0, 10, 2], y_range=[0, 10, 2], x_length=8.6, y_length=5.0, tips=False,
                  axis_config={"color": T["rule"], "stroke_width": 3, "include_ticks": False}).move_to([0, -0.6, 0])
        xl = label(P.get("x_label") or "Quantity", 26, T["muted"]).next_to(ax.x_axis, DOWN, buff=0.25).align_to(ax.x_axis, RIGHT)
        yl = label(P.get("y_label") or "Price", 26, T["muted"]).next_to(ax.y_axis, UP, buff=0.2).align_to(ax.y_axis, LEFT)
        curves = P["curves"]
        trackers = [ValueTracker(0.0) for _ in curves]
        colors = [T["ink"], T["accent_2"], T["muted"]]

        def graph(i):
            cv = curves[i]
            return ax.plot(_line(cv["slope"], trackers[i].get_value()), x_range=[0.3, 9.7], color=colors[i], stroke_width=5)

        plots = [always_redraw(lambda i=i: graph(i)) for i in range(len(curves))]
        tags = [always_redraw(lambda i=i: label(curves[i]["label"], 26, colors[i], bold=True)
                              .next_to(ax.c2p(9.7, _line(curves[i]["slope"], trackers[i].get_value())(9.7)), RIGHT, buff=0.15))
                for i in range(len(curves))]
        up = next((i for i, c in enumerate(curves) if c["slope"] == "up"), None)
        dn = next((i for i, c in enumerate(curves) if c["slope"] == "down"), None)

        def eq_at(a, b):
            # 1.5 + 0.7(x - a) = 8.5 - 0.7(x - b)  ->  x = (7 + 0.7a + 0.7b) / 1.4
            x = (7 + 0.7 * a + 0.7 * b) / 1.4
            return x, _line("up", a)(x)

        def eq():
            return eq_at(trackers[up].get_value(), trackers[dn].get_value())

        steps = [(AnimationGroup(Create(ax), FadeIn(xl), FadeIn(yl)), 0.8),
                 (AnimationGroup(*[Create(p) for p in plots], *[FadeIn(t) for t in tags]), 1.0)]
        extras = []
        if up is not None and dn is not None:
            dot = always_redraw(lambda: Dot(ax.c2p(*eq()), radius=0.11, color=T["pen"]))
            guides = always_redraw(lambda: VGroup(
                DashedLine(ax.c2p(eq()[0], 0), ax.c2p(*eq()), color=T["pen"], stroke_width=2.5),
                DashedLine(ax.c2p(0, eq()[1]), ax.c2p(*eq()), color=T["pen"], stroke_width=2.5)))
            ghost = Dot(ax.c2p(*eq()), radius=0.09, color=T["muted"], fill_opacity=0.6)
            steps.append((AnimationGroup(FadeIn(dot, scale=0.5), Create(guides)), 0.6))
            extras = [ghost, dot]
        ghosts = [ax.plot(_line(c["slope"], 0.0), x_range=[0.3, 9.7], color=T["rule"], stroke_width=3) for c in curves]
        steps.append((AnimationGroup(*[FadeIn(g) for g in ghosts], *([FadeIn(extras[0])] if extras else [])), 0.2))
        moves = [tr.animate.set_value(10 * c["shift"]) for tr, c in zip(trackers, curves, strict=True) if c.get("shift")]
        steps.append((AnimationGroup(*moves, rate_func=smooth), 1.6))
        if extras:
            final = eq_at(10 * curves[up].get("shift", 0.0), 10 * curves[dn].get("shift", 0.0))
            steps.append((Create(pen_ring(Dot(ax.c2p(*final), radius=0.15), pad=0.2, seed=3)), 0.5))
        self.run(steps)


SCENES = {"flow": "Flow", "breakdown": "Breakdown", "cycle": "Cycle", "transform": "Transform",
          "curve_shift": "CurveShift"}
