# ManimGL test scene in the Line Item look. The fare figures are illustrative, NOT verified data.
# Render: xvfb-run -a manimgl tools/manim/line_item_chart_demo.py Fares -w --hd -c "#EEE8DC"  (see docs/MANIM.md)
from manimlib import *

PAPER = "#EEE8DC"; INK = "#17191E"; PEN = "#D8452B"; RULE = "#CFC6B4"; MUTED = "#6E6A62"

class Fares(Scene):
    def construct(self):
        title = Text("Average US domestic fare, inflation-adjusted", font="Libre Franklin", weight=BOLD).set_color(INK).scale(0.6).to_edge(UP).shift(LEFT * 1.5)
        axes = Axes(x_range=(0, 45, 5), y_range=(0, 800, 200), width=11, height=5.2,
                    axis_config=dict(stroke_color=RULE, stroke_width=2, include_tip=False)).center().shift(DOWN * 0.4)
        years = list(range(1980, 2025, 5)) + [2024]
        fares = [780, 690, 610, 560, 520, 470, 430, 400, 390, 397]
        line = axes.get_graph(lambda x: float(np.interp(x + 1980, years, fares)), x_range=(0, 44), color=INK, stroke_width=6)
        labels = VGroup(*[Text(str(1980 + d), font="DM Mono").set_color(MUTED).scale(0.4).next_to(axes.c2p(d, 0), DOWN, buff=0.2) for d in range(0, 45, 10)])
        ylabels = VGroup(*[Text(f"${v}", font="DM Mono").set_color(MUTED).scale(0.4).next_to(axes.c2p(0, v), LEFT, buff=0.2) for v in range(200, 801, 200)])
        grid = VGroup(*[Line(axes.c2p(0, v), axes.c2p(45, v), stroke_color=RULE, stroke_width=1) for v in range(200, 801, 200)])
        self.add(grid)
        self.play(FadeIn(title, shift=DOWN * 0.2), ShowCreation(axes), FadeIn(labels), FadeIn(ylabels), run_time=1)
        self.play(ShowCreation(line), run_time=3, rate_func=smooth)
        end = axes.c2p(44, 397)
        dot = Dot(end, radius=0.08, fill_color=PEN)
        ring = Circle(radius=0.45, stroke_color=PEN, stroke_width=5).move_to(end).stretch(1.25, 0).rotate(0.2)
        note = Text("half of 1980", font="Patrick Hand").set_color(PEN).scale(0.7).next_to(ring, UP + LEFT * 0.2)
        self.play(FadeIn(dot, scale=0.5), ShowCreation(ring), run_time=0.8)
        self.play(Write(note), run_time=0.8)
        big = Text("-49%", font="DM Mono", weight=BOLD).set_color(PEN).scale(1.6).to_corner(UR).shift(DOWN * 0.8)
        self.play(TransformFromCopy(note, big), run_time=1)
        self.wait(1.5)
