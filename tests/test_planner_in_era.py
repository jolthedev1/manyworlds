"""The shot planner never sees a picture whose own evidence puts it in another era (studio/planner/stage.py in_era)."""
import json
from dataclasses import dataclass
from pathlib import Path

from studio.planner.stage import in_era


@dataclass
class _A:
    file: Path


def test_pictures_from_another_era_are_left_out_and_undated_ones_stay(tmp_path):
    rows = [{"file": "a.jpg", "title": "Press room, 1962", "year": 1962, "era": [1963, 1963]},
            {"file": "b.jpg", "title": "Coin press", "year": 2019, "era": [1963, 1963]},
            {"file": "c.jpg", "title": "Tanks", "era": [1963, 1963]}]
    m = tmp_path / "manifest.json"
    m.write_text(json.dumps(rows))
    said = []
    keep = in_era([_A(tmp_path / r["file"]) for r in rows], [m], tmp_path, say=said.append)
    assert [Path(a.file).name for a in keep] == ["a.jpg", "c.jpg"]
    assert said and "another era" in said[0]


def test_no_era_known_keeps_everything(tmp_path):
    m = tmp_path / "manifest.json"
    m.write_text(json.dumps([{"file": "b.jpg", "title": "Coin press", "year": 2019}]))
    assert len(in_era([_A(tmp_path / "b.jpg")], [m], tmp_path)) == 1
