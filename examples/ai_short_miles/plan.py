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
S = Path(sys.argv[1]); PUB = S / "public"; FPS = 30; DUR = 30.6
f = lambda s: int(round(s * FPS))
words = json.loads((S / "words.json").read_text())
al = WordAlignment(audio_file=str(S / "vo.wav"), duration=30.0, method="fish",
                   words=[Word(word=t, start=a, end=b) for t, a, b in words])
# audio
a = PUB / "a"; a.mkdir(exist_ok=True)
bed = synth_bed("curious", DUR, a / "bed.wav", intensity=0.45)
sfx = [SfxPlacement(synth_sfx("whoosh", a / "whoosh.wav"), 14.65, -14),
       SfxPlacement(synth_sfx("hit", a / "hit.wav", seed=2), 21.5, -12),
       SfxPlacement(synth_sfx("sub_drop", a / "drop.wav"), 25.6, -12)]
mix(S / "vo.wav", a / "mix.wav", music=[(bed, 0.0, -20.0)], sfx=sfx, duration=DUR)
SHOTS = [("airfield", 0.0, 4.1), ("engines", 4.1, 6.1), ("furnace", 6.1, 9.45), ("bankhall", 9.45, 13.35),
         ("model", 13.35, 14.8), ("miles", 14.8, 16.2), ("scale", 16.2, 21.5), ("compare", 21.5, 25.65),
         ("flyingbank", 25.65, DUR)]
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
                                src=f"v/{name}.mp4",
                                transition_in="crossfade" if name in ("flyingbank",) else "hard_cut"))
emph = [RenderEmphasis(start_frame=f(7.15), end_frame=f(9.4), kind="number", position="lower_left",
                       words=[RenderEmphasisWord(text="$40M", start_frame=f(7.2), end_frame=f(8.1), key=True),
                              RenderEmphasisWord(text="a day", start_frame=f(8.48), end_frame=f(9.0))]),
        RenderEmphasis(start_frame=f(19.15), end_frame=f(21.45), kind="number", position="lower_left",
                       words=[RenderEmphasisWord(text="$21.9B", start_frame=f(19.2), end_frame=f(20.6), key=True)])]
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
plan = RenderPlan(video_id="v30", fps=FPS, duration_frames=f(DUR), palette=pal, typography=bible.typography,
                  beats=beats, captions=caps, burn_in_captions=False, caption_preset="documentary",
                  emphasis=emph, audio=[RenderAudio(src="a/mix.wav")])
pp = S / "plan.json"; pp.write_text(plan.model_dump_json(indent=1))
import shutil; shutil.copytree(Path("renderer/public/fonts"), PUB / "fonts", dirs_exist_ok=True)
if "--render" in sys.argv:
    print(render(plan, S / "v30.mp4", public_dir=PUB, plan_path=pp))
from studio.render import srt
(S / "v30.srt").write_text(srt(caps, FPS))
