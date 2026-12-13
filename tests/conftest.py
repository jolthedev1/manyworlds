import pytest

from studio.db import connect
from studio.schemas.shotlist import ShotList
from studio.schemas.voice import Word, WordAlignment
from studio.store import ArtifactStore


@pytest.fixture
def conn(tmp_path):
    return connect(tmp_path / "t.db")


@pytest.fixture
def store(conn, tmp_path):
    return ArtifactStore(conn, tmp_path)


def make_alignment(n=12, gap_every=4):
    words, t = [], 0.3
    for i in range(n):
        words.append(Word(word=f"w{i}", start=t, end=t + 0.3))
        t += 0.3 + (0.4 if (i + 1) % gap_every == 0 else 0.05)
    return WordAlignment(audio_file="vo.wav", duration=t + 0.2, words=words, method="test")


def make_shotlist(spans=((0, 3), (4, 7), (8, 11)), types=("ai_still", "motion_graphic", "stock")):
    beats = []
    for i, ((a, b), t) in enumerate(zip(spans, types)):
        shot = {"type": t, "prompt_or_query": f"query {i}"}
        if t == "motion_graphic":
            shot["graphic"] = {"component": "big_number", "props": {"value": 6.8, "label": "borrowed"}}
        beats.append({"id": f"b{i}", "words": {"from": a, "to": b}, "intent": "show the thing", "shot": shot})
    return ShotList.model_validate({"video_id": "v1", "channel": "c", "vo": {"file": "vo.wav", "alignment": "w.json"},
                                    "beats": beats})
