"""Audio reading: 24-bit PCM, non-WAV formats and resampling to the mix rate (music libraries
are often 44.1 kHz, 24-bit or MP3)."""
import subprocess
import wave

import numpy as np
import pytest

from studio.providers.local import SAMPLE_RATE, read_wav


def _tone(n, rate, hz=440.0):
    return 0.5 * np.sin(2 * np.pi * hz * np.arange(n) / rate)


def _write(path, x, rate, width):
    scale = {2: 32767, 3: 8388607}[width]
    ints = np.round(x * scale).astype(np.int32)
    raw = ints.astype("<i2").tobytes() if width == 2 else b"".join(
        int(v).to_bytes(3, "little", signed=True) for v in ints)
    with wave.open(str(path), "wb") as w:
        w.setnchannels(1), w.setsampwidth(width), w.setframerate(rate), w.writeframes(raw)


def test_24bit_wav_reads_as_signal_not_noise(tmp_path):
    x = _tone(4800, 48000)
    _write(tmp_path / "t.wav", x, 48000, 3)
    y, rate = read_wav(tmp_path / "t.wav")
    assert rate == 48000 and len(y) == len(x)
    assert np.max(np.abs(y - x)) < 1e-4


def test_resample_keeps_duration_and_pitch(tmp_path):
    x = _tone(44100, 44100)  # one second at 44.1 kHz
    _write(tmp_path / "t.wav", x, 44100, 2)
    y, rate = read_wav(tmp_path / "t.wav", SAMPLE_RATE)
    assert rate == SAMPLE_RATE
    assert abs(len(y) - SAMPLE_RATE) <= 64
    spec = np.abs(np.fft.rfft(y[:SAMPLE_RATE]))
    peak = np.argmax(spec) * SAMPLE_RATE / len(y[:SAMPLE_RATE])
    assert abs(peak - 440) < 3


def test_mp3_is_decoded(tmp_path):
    _write(tmp_path / "t.wav", _tone(48000, 48000), 48000, 2)
    r = subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", str(tmp_path / "t.wav"), str(tmp_path / "t.mp3")], check=False)
    if r.returncode:
        pytest.skip("ffmpeg has no mp3 encoder")
    y, rate = read_wav(tmp_path / "t.mp3")
    assert rate == SAMPLE_RATE and abs(len(y) / rate - 1.0) < 0.1
    assert 0.2 < np.max(np.abs(y)) < 0.7
