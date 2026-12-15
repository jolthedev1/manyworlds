import numpy as np

from studio.audio import insert_pauses
from studio.providers.local import read_wav, write_wav


def test_pause_lands_in_the_gap_and_shifts_later_words(tmp_path):
    sr = 48000
    tone = lambda s: (0.3 * np.sin(np.linspace(0, 2000 * s, int(sr * s)))).astype(np.float32)
    gap = np.zeros(int(0.2 * sr), np.float32)
    write_wav(tmp_path / "vo.wav", np.concatenate([tone(1.0), gap, tone(1.0)]), sr)
    words = [("not", 0.0, 1.0), ("planes", 1.2, 2.2)]
    new = insert_pauses(tmp_path / "vo.wav", tmp_path / "out.wav", words, [(1, 0.5)])
    y, _ = read_wav(tmp_path / "out.wav")
    assert abs(len(y) / sr - 2.7) < 0.01
    assert new[0] == ("not", 0.0, 1.0) and new[1] == ("planes", 1.7, 2.7)
    mid = y[int(1.05 * sr):int(1.55 * sr)]  # the old gap plus the new silence: quiet throughout
    assert np.abs(mid).max() < 1e-3
    assert np.abs(y[int(1.8 * sr):int(2.0 * sr)]).max() > 0.1  # the second word is intact after the pause


def test_mix_keeps_the_music_tail_after_the_voice_ends(tmp_path):
    from studio.audio import mix
    sr = 48000
    write_wav(tmp_path / "vo.wav", (0.3 * np.sin(np.linspace(0, 3000, sr))).astype(np.float32), sr)        # 1 s voice
    write_wav(tmp_path / "m.wav", (0.3 * np.sin(np.linspace(0, 9000, 3 * sr))).astype(np.float32), sr)     # 3 s music
    out = mix(tmp_path / "vo.wav", tmp_path / "mix.wav", music=[(tmp_path / "m.wav", 0.0, -6.0)], duration=3.0)
    y, r = read_wav(out)
    assert abs(len(y) / r - 3.0) < 0.05
    assert np.abs(y[int(2.2 * r):int(2.8 * r)]).max() > 0.02   # the music is still playing after the voice
