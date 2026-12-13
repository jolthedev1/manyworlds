"""A committed library index whose media is absent (fresh clone) must not break a render."""
import json

from studio.agents.archivist import LocalLibrary, find


def test_missing_media_is_skipped(tmp_path):
    (tmp_path / "here.jpg").write_bytes(b"x")
    items = [
        {"file": "gone.jpg", "title": "card reader terminal", "source_name": "w", "source_url": "https://e/1",
         "license_type": "public_domain", "tags": ["card", "reader"]},
        {"file": "here.jpg", "title": "card terminal", "source_name": "w", "source_url": "https://e/2",
         "license_type": "public_domain", "tags": ["card"]},
    ]
    (tmp_path / "library.json").write_text(json.dumps(items))
    lib = LocalLibrary(tmp_path)
    hits = lib.search("card reader terminal", "stock")
    assert [h.path.name for h in hits] == ["here.jpg"]
    assert find([lib], "card reader terminal", "stock").path.name == "here.jpg"
