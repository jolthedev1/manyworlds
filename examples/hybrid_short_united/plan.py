import json, sys
from pathlib import Path
from studio.audio import SfxPlacement, mix
from studio.music import synth_bed
from studio.sound import synth_sfx
from studio.render import captions_from_alignment, render
from studio.schemas.voice import Word, WordAlignment
from studio.schemas.channel import ChannelBible, Palette
from studio.schemas.render_plan import (RenderPlan, RenderBeat, RenderEmphasis, RenderEmphasisWord, RenderAudio,
                                        RenderCaption)
from studio.schemas.graphics import validate_props
S = Path(sys.argv[1]); PUB = S / "public"; FPS = 30; DUR = 41.0
f = lambda s: int(round(s * FPS))
words = json.loads((S / "words.json").read_text())
al = WordAlignment(audio_file=str(S / "vo.wav"), duration=40.36, method="fish",
                   words=[Word(word=t, start=a, end=b) for t, a, b in words])
# audio
a = PUB / "a"; a.mkdir(exist_ok=True)
bed = synth_bed("curious", DUR, a / "bed.wav", intensity=0.45)
sfx = [SfxPlacement(synth_sfx("whoosh", a / "whoosh.wav"), 8.2, -16),
       SfxPlacement(synth_sfx("whoosh", a / "whoosh2.wav", seed=3), 24.15, -14),
       SfxPlacement(synth_sfx("hit", a / "hit.wav", seed=2), 31.3, -12),
       SfxPlacement(synth_sfx("sub_drop", a / "drop.wav"), 35.7, -12)]
mix(S / "vo.wav", a / "mix.wav", music=[(bed, 0.0, -20.0)], sfx=sfx, duration=DUR)
# real archive first (mounted prints of United's own 1945-60 posters), then the generated gouache scenes
SHOTS = [("triptych", 0.0, 4.9), ("yosemite", 4.9, 5.95), ("hawaii", 5.95, 7.0), ("newyork", 7.0, 8.35),
         ("airfield", 8.35, 12.85), ("engines", 12.85, 14.7), ("furnace", 14.7, 18.65), ("bankhall", 18.65, 22.85),
         ("model", 22.85, 24.3), ("miles", 24.3, 25.7), ("scale", 25.7, 31.3), ("compare", 31.3, 35.7),
         ("flyingbank", 35.7, DUR)]
CREDIT = "Posters: United Air Lines, 1945-1960. Library of Congress"
PRINTS = {"triptych", "yosemite", "hawaii", "newyork"}
beats = []
for name, s0, s1 in SHOTS:
    if name == "compare":
        g = {"component": "comparison", "props": {
            "kicker": "Spring 2020",
            "left": {"label": "Loyalty program", "value": 21.9, "prefix": "$", "suffix": "B", "decimals": 1,
                     "caption": "appraised value", "tone": "accent"},
            "right": {"label": "The whole airline", "value": 10, "prefix": "~$", "suffix": "B", "decimals": 0,
                      "caption": "stock market value"},
            "source": "Sources: United Airlines 8-K (June 2020); market value approximate"}}
        validate_props("comparison", g["props"])
        beats.append(RenderBeat(id=name, start_frame=f(s0), duration_frames=f(s1) - f(s0), kind="graphic",
                                graphic=g, transition_in="hard_cut"))
    else:
        beats.append(RenderBeat(id=name, start_frame=f(s0), duration_frames=f(s1) - f(s0), kind="video",
                                src=f"v/{name}.mp4", credit=CREDIT if name in PRINTS else None,
                                transition_in="crossfade" if name in ("flyingbank", "airfield") else "hard_cut"))
emph = [RenderEmphasis(start_frame=f(15.95), end_frame=f(18.5), kind="number", position="lower_left",
                       words=[RenderEmphasisWord(text="$40M", start_frame=f(16.0), end_frame=f(16.9), key=True),
                              RenderEmphasisWord(text="a day", start_frame=f(17.36), end_frame=f(18.1))]),
        RenderEmphasis(start_frame=f(28.85), end_frame=f(31.25), kind="number", position="lower_left",
                       words=[RenderEmphasisWord(text="$21.9B", start_frame=f(28.9), end_frame=f(30.3), key=True)])]
bible = ChannelBible.model_validate_json(Path("fixtures/channel_business.json").read_text())
pal = Palette(background="#E9DFC9", surface="#DED2B8", text="#22344A", muted="#5E6A72", accent="#D9822B",
              accent_2="#6E8B74", negative="#A63D2F")
# captions: the script's own words (with punctuation) on the TTS timings, broken at sentence ends
import re
toks = [p for t in (S / "script.txt").read_text().split() for p in re.findall(r"[^-]+-?", t)]
assert len(toks) == len(words), (len(toks), len(words))
caps, cur = [], []
for k, (tok, (_, t0, t1)) in enumerate(zip(toks, words)):
    cur.append((tok, t0, t1))
    end = tok[-1] in ".?!" or (tok[-1] == "," and len(cur) >= 4) or len(cur) >= 7
    if end or k == len(toks) - 1:
        caps.append(RenderCaption(start_frame=f(cur[0][1]), end_frame=f(cur[-1][2] + 0.25),
                                  text=" ".join(x[0] for x in cur).replace("- ", "-")))
        cur = []
for a_, b_ in zip(caps, caps[1:]):
    a_.end_frame = min(a_.end_frame, b_.start_frame)
plan = RenderPlan(video_id="v31", fps=FPS, duration_frames=f(DUR), palette=pal, typography=bible.typography,
                  beats=beats, captions=caps, burn_in_captions=False, caption_preset="documentary",
                  emphasis=emph, audio=[RenderAudio(src="a/mix.wav")])
pp = S / "plan.json"; pp.write_text(plan.model_dump_json(indent=1))
import shutil; shutil.copytree(Path("renderer/public/fonts"), PUB / "fonts", dirs_exist_ok=True)
if "--render" in sys.argv:
    print(render(plan, S / "v31.mp4", public_dir=PUB, plan_path=pp))
from studio.render import srt
(S / "v31.srt").write_text(srt(caps, FPS))
