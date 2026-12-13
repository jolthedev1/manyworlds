"""v1.3: sourced footage's own sound as ambience, judged per clip, J-cut into establishing shots."""

from __future__ import annotations
import pytest

import numpy as np

from studio.providers.local import SAMPLE_RATE as SR, write_wav
from studio.schemas.voice import Word, WordAlignment
from studio.sound import judge_source_audio, plan_sound, render_sound

from .conftest import make_shotlist
from .test_judges_render import BIBLE


def _noise(path, seconds=3.0, db=-30.0, seed=1):
    rng = np.random.default_rng(seed)
    x = rng.normal(0, 1, int(seconds * SR))
    x = x / np.sqrt(np.mean(x ** 2)) * 10 ** (db / 20)
    write_wav(path, x)
    return path


def _tone(path, seconds=3.0):
    t = np.arange(int(seconds * SR)) / SR
    write_wav(path, 0.3 * np.sin(2 * np.pi * 440 * t))
    return path


def test_source_audio_judgement(tmp_path):
    assert judge_source_audio(_noise(tmp_path / "amb.wav"))[0]
    ok, why = judge_source_audio(_noise(tmp_path / "quiet.wav", db=-70))
    assert not ok and "silent" in why
    ok, why = judge_source_audio(_tone(tmp_path / "music.wav"))
    assert not ok and "music" in why




def test_ambience_is_planned_judged_jcut_and_lifted_in_pauses(tmp_path):
    from studio.schemas.editorial import EditorialNote
    sl = make_shotlist(types=("stock", "stock", "ai_still"))
    words, t = [], 0.3
    for i in range(12):
        words.append(Word(word=f"w{i}", start=t, end=t + 0.3))
        t += 0.35 + (1.6 if i == 6 else 0.0)  # a deliberate pause inside beat b1
    al = WordAlignment(audio_file="vo.wav", duration=t + 0.3, words=words, method="test")
    sl = sl.resolve_timing(al)
    sl.beats[0].asset.source_audio = str(_noise(tmp_path / "b0.wav", seed=2))
    sl.beats[1].asset.source_audio = str(_noise(tmp_path / "b1.wav", seed=3))
    sl.beats[1].asset.source_audio_preroll = 0.6  # the clip's sound was cut 0.6 s before its picture
    sl.beats[1].editorial = EditorialNote(purposes=["establish"])
    sl.beats[2].asset.source_audio = str(_tone(tmp_path / "b2.wav"))
    plan = plan_sound(sl, al, BIBLE)
    amb = {a.beat_id: a for a in plan.ambience}
    assert set(amb) == {"b0", "b1"} and "music" in plan.skipped_ambience["b2"]
    b1 = sl.beats[1]
    assert amb["b1"].at < b1.start and "J-cut" in amb["b1"].why  # hear the place before we see it
    assert amb["b1"].gain_db > BIBLE.sound.source_audio_db and "pause" in amb["b1"].why
    assert amb["b0"].at == 0.0  # nothing before the first frame
    # the sound under the J-cut is the clip's own sound from before clip_in, so it stays in sync with the picture
    lead = b1.start - amb["b1"].at
    assert amb["b1"].skip == pytest.approx(0.6 - lead)
    args = render_sound(plan, tmp_path / "snd", BIBLE, sl.duration)
    assert any(p.path.name.startswith("amb_") for p in args["sfx"])
    off = BIBLE.model_copy(update={"sound": BIBLE.sound.model_copy(update={"source_audio": False})})
    assert plan_sound(sl, al, off).ambience == []



def test_no_jcut_without_preroll_keeps_sound_in_sync(tmp_path):
    from studio.schemas.editorial import EditorialNote
    sl = make_shotlist(spans=((0, 5), (6, 11)), types=("stock", "stock"))
    words = [Word(word=f"w{i}", start=0.3 + 0.35 * i, end=0.6 + 0.35 * i) for i in range(12)]
    al = WordAlignment(audio_file="vo.wav", duration=5.0, words=words, method="test")
    sl = sl.resolve_timing(al)
    sl.beats[1].asset.source_audio = str(_noise(tmp_path / "b1.wav", seed=3))
    sl.beats[1].editorial = EditorialNote(purposes=["establish"])
    amb = {a.beat_id: a for a in plan_sound(sl, al, BIBLE).ambience}
    assert amb["b1"].at == sl.beats[1].start and amb["b1"].skip == 0.0


def test_act_mood_falls_back_to_bible_stage():
    from studio.schemas.shotlist import Act
    sl = make_shotlist(spans=((0, 5), (6, 11)), types=("stock", "stock"))
    words = [Word(word=f"w{i}", start=0.3 + 0.35 * i, end=0.6 + 0.35 * i) for i in range(12)]
    al = WordAlignment(audio_file="vo.wav", duration=5.0, words=words, method="test")
    sl.acts = [Act(id="a1", name="Cold open", start_word=0), Act(id="a2", name="Reveal", start_word=6, music="")]
    sl = sl.resolve_timing(al)
    moods = [m.mood for m in plan_sound(sl, al, BIBLE).music]
    assert moods == [BIBLE.sound.music_by_stage["cold_open"], BIBLE.sound.music_by_stage["reveal"]]
