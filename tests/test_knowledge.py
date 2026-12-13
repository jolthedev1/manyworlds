from studio import knowledge


def _e(path, **kw):
    meta = {"id": "x", "title": "T", "decision_points": "director", "tags": "", "kind": "principle",
            "status": "adopted", "updated": "2026-01-01", **kw}
    path.write_text("---\n" + "\n".join(f"{k}: {v}" for k, v in meta.items()) + "\n---\nbody text " + meta["id"])


def test_lookup_ranks_owner_preferences_first_and_skips_drafts(tmp_path):
    _e(tmp_path / "a.md", id="tech", kind="technique", tags="i2v")
    _e(tmp_path / "b.md", id="pref", kind="owner_preference", decision_points="all")
    _e(tmp_path / "c.md", id="draft", status="draft")
    _e(tmp_path / "d.md", id="other", decision_points="sound")
    _e(tmp_path / "e.md", id="old", tags="captions", updated="2025-01-01")
    _e(tmp_path / "f.md", id="new", tags="captions", updated="2026-06-01")
    es = knowledge.load(tmp_path)
    got = [e.id for e in knowledge.lookup("director", tags=["captions"], entries=es)]
    assert got[0] == "pref" and "draft" not in got and "other" not in got
    assert got.index("new") < got.index("old") < got.index("tech")
    assert [e.id for e in knowledge.lookup("director", entries=es, budget_chars=30)] == ["pref"]


def test_brief_is_empty_without_entries_and_can_be_disabled(tmp_path, monkeypatch):
    assert knowledge.load(tmp_path / "missing") == []
    assert "House knowledge" in knowledge.brief("director")  # the repo's seed entries
    monkeypatch.setenv("STUDIO_KNOWLEDGE", "0")
    assert knowledge.brief("director") == ""


def test_seed_entries_parse():
    es = knowledge.load()
    assert len(es) >= 8 and all(e.title and e.body and e.decision_points for e in es)
    assert len({e.id for e in es}) == len(es)
