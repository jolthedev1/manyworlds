"""Builds fixtures/motion/legacy_stage_plan.json: a plan written before the v2.6 motion fields (hard cuts,
crossfades, whips, a dip to black, Stage scenes and kit charts on the demo pictures). Its golden frames
(golden/*.png, rendered by the pre-v2.6 renderer) prove old plans still render identically."""
import json
from pathlib import Path

from studio.schemas.channel import ChannelBible
from studio.schemas.render_plan import RenderBeat, RenderPlan, RenderSync, RenderTexture
from studio.schemas.stage import StageStyle
from studio.stage import render_stage

HERE = Path(__file__).parent
ROOT = HERE.parent.parent
BIBLE = ChannelBible.model_validate_json((ROOT / "fixtures/channel_business.json").read_text())

SCENES = [
    ("hero", "hero_number", {"value": 21.9, "prefix": "$", "suffix": "B", "decimals": 1, "pill": "June 2020",
                             "sub": "what one part was worth"}, [{"frame": 14, "event": "land"}], "hard_cut", 45),
    ("quote", "doc_quote", {"text": "Multiplying 2019 EBITDA by a factor of 12 equates to a valuation of approximately $21.9 billion.",
                            "highlight": "approximately $21.9 billion", "source": "Form 8-K · June 15, 2020"},
     [{"frame": 10, "event": "highlight"}], "crossfade", 45),
    ("roster", "portrait_roster", {"title": "Who runs it", "people": [
        {"src": "demo/archive.jpg", "name": "A. Archive", "role": "CEO", "highlight": True},
        {"src": "demo/harbor.jpg", "name": "B. Harbor", "role": "CFO"},
        {"src": "demo/desert.jpg", "name": "C. Desert", "role": "COO"}]}, [], "whip", 45),
    ("bars", "bar_chart", {"title": "Lent against the miles", "value_prefix": "$", "value_suffix": "B", "decimals": 1,
                           "bars": [{"label": "United", "value": 6.8, "highlight": True}, {"label": "Delta", "value": 9.0}]},
     [], "dip_to_black", 45),
    ("plate", "illustration_plate", {"src": "demo/skyline.jpg", "caption": "illustration"}, [], "crossfade", 45),
]


def build() -> RenderPlan:
    beats, t = [], 0
    for bid, comp, props, sync, tr, d in SCENES:
        beats.append(RenderBeat(id=bid, start_frame=t, duration_frames=d, kind="graphic",
                                graphic={"component": comp, "props": props},
                                sync=[RenderSync(**s) for s in sync], transition_in=tr))
        t += d
    return RenderPlan(schema_version="1.2", video_id="motion-legacy", fps=30, duration_frames=t, palette=BIBLE.palette,
                      typography=BIBLE.typography, beats=beats, texture=RenderTexture(), brand=BIBLE.brand,
                      stage=render_stage(StageStyle(), [(0.0, "The valuation"), (3.0, "The people")]))


# frames inside every transition and on settled scenes
GOLDEN_FRAMES = [10, 30, 49, 70, 94, 120, 134, 140, 160, 184, 200]

if __name__ == "__main__":
    (HERE / "legacy_stage_plan.json").write_text(build().model_dump_json(indent=1))
    print("ok")
