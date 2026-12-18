
import pytest

from studio import knowledge, notion_sync as ns

KNOWLEDGE_DS, DECISIONS_DS = "test-knowledge-ds", "test-decisions-ds"


@pytest.fixture(autouse=True)
def _notion_sources(monkeypatch):
    monkeypatch.delenv("STUDIO_NOTION_SOURCES", raising=False)
    monkeypatch.setenv("STUDIO_NOTION_KNOWLEDGE_DS", KNOWLEDGE_DS)
    monkeypatch.setenv("STUDIO_NOTION_DECISIONS_DS", DECISIONS_DS)


def _page(rid, name, summary, evidence="Owner directive", state="Active", discipline="Editing", pid="p1"):
    rt = lambda s: {"type": "rich_text", "rich_text": [{"plain_text": s}]}
    sel = lambda s: {"type": "select", "select": {"name": s} if s else None}
    return {"id": pid, "url": f"https://notion.so/{pid}", "properties": {
        "Record ID": rt(rid), "Name": {"type": "title", "title": [{"plain_text": name}]},
        "Summary": rt(summary), "Keywords": rt("b-roll story beat"), "Evidence": sel(evidence),
        "State": sel(state), "Discipline": sel(discipline), "Reviewed": {"type": "date", "date": {"start": "2026-12-12"}}}}


class FakeNotion:
    def __init__(self, pages, fail=False):
        self.pages, self.fail, self.calls = pages, fail, []

    def __call__(self, method, url, body):
        self.calls.append((method, url, body))
        if self.fail:
            raise OSError("network down")
        if url.endswith("/query"):
            db = "knowledge" if KNOWLEDGE_DS in url else "decisions"
            return {"results": self.pages.get(db, []), "has_more": False}
        return {"id": "new-page"}


def test_pull_writes_mirror_and_maps_evidence(tmp_path):
    fake = FakeNotion({"knowledge": [
        _page("MW-K-001", "Visual intent before asset search", "Choose by beat.", pid="a"),
        _page("MW-K-003", "Narration-led timeline", "Anchor to words.", "Hypothesis", "Needs review", pid="b")]})
    rep = ns.pull(transport=fake, cache=tmp_path)
    assert rep["ok"] and rep["written"] == 2
    es = {e.id: e for e in knowledge.load(tmp_path)}
    assert es["MW-K-001"].kind == "owner_preference" and es["MW-K-001"].status == "adopted"
    assert "editor" in es["MW-K-001"].decision_points and es["MW-K-001"].evidence == "Owner directive"
    assert es["MW-K-003"].status == "draft"  # needs review -> never served to agents
    assert [e.id for e in knowledge.lookup("editor", entries=list(es.values()))] == ["MW-K-001"]
    assert ns.age_hours(tmp_path) < 0.01


def test_pull_failure_keeps_cache(tmp_path):
    ns.pull(transport=FakeNotion({"knowledge": [_page("MW-K-001", "A", "b")]}), cache=tmp_path)
    rep = ns.pull(transport=FakeNotion({}, fail=True), cache=tmp_path)
    assert not rep["ok"] and "network down" in rep["error"]
    assert (tmp_path / "mw-k-001.md").exists()


def test_pull_removes_records_deleted_upstream(tmp_path):
    ns.pull(transport=FakeNotion({"knowledge": [_page("MW-K-001", "A", "b"), _page("MW-K-002", "C", "d", pid="x")]}),
            cache=tmp_path)
    rep = ns.pull(transport=FakeNotion({"knowledge": [_page("MW-K-001", "A", "b")]}), cache=tmp_path)
    assert rep["removed"] == 1 and not (tmp_path / "mw-k-002.md").exists()


def test_refresh_if_stale_respects_age_and_switch(tmp_path, monkeypatch):
    fake = FakeNotion({"knowledge": [_page("MW-K-001", "A", "b")]})
    assert ns.refresh_if_stale(transport=fake, cache=tmp_path)["ok"]
    n = len(fake.calls)
    assert ns.refresh_if_stale(transport=fake, cache=tmp_path) is None and len(fake.calls) == n
    monkeypatch.setenv("STUDIO_NOTION_SYNC", "0")
    assert ns.refresh_if_stale(max_age_h=0, transport=fake, cache=tmp_path) is None


def _existing():
    return [ns.Record.from_page(_page("MW-K-001", "Visual intent before asset search", "x"), "knowledge"),
            ns.Record.from_page(_page("MW-K-013", "Style consistency without sameness", "y", pid="z"), "knowledge")]


def test_contribute_dry_run_assigns_next_id_and_does_not_write():
    fake = FakeNotion({})
    d = ns.Draft("Thumbnail concept before styling", "Concept beats checklist features.", evidence="Researched",
                 discipline="Audience", provenance="Eden study, 2026; secondary report")
    out = ns.contribute(d, transport=fake, existing=_existing())
    assert out == {"action": "create", "record_id": "MW-K-014", "written": False}
    assert fake.calls == []


def test_contribute_skips_near_duplicate():
    d = ns.Draft("Visual intent before asset search", "same idea", provenance="agent", discipline="Editing")
    out = ns.contribute(d, transport=FakeNotion({}), existing=_existing(), write=True)
    assert out["action"] == "skip_duplicate" and out["record_id"] == "MW-K-001"


def test_contribute_never_overwrites_owner_directive_and_writes_when_enabled():
    fake = FakeNotion({})
    d = ns.Draft("Visual intent before asset search", "edit", provenance="agent", record_id="MW-K-001")
    assert ns.contribute(d, transport=fake, existing=_existing(), write=True)["action"] == "skip_duplicate"
    d2 = ns.Draft("New finding", "z", provenance="test run 2026-12-13", evidence="Tested", discipline="QC")
    out = ns.contribute(d2, transport=fake, existing=_existing(), write=True)
    assert out["written"] and out["page_id"] == "new-page"
    method, url, body = fake.calls[-1]
    assert method == "POST" and body["parent"]["data_source_id"] == KNOWLEDGE_DS
    assert body["properties"]["State"]["select"]["name"] == "Needs review"


@pytest.mark.parametrize("kw,msg", [
    ({"evidence": "Owner directive"}, "may not"),
    ({"evidence": "Production-proven"}, "may not"),
    ({"provenance": ""}, "provenance"),
    ({"summary": "use key ntn_abc123"}, "credential"),
    ({"state": "Active"}, "Needs review"),
])
def test_draft_validation(kw, msg):
    base = dict(name="n", summary="s", provenance="p")
    with pytest.raises(ValueError, match=msg):
        ns.Draft(**{**base, **kw}).validate()


def test_brief_labels_evidence(tmp_path, monkeypatch):
    ns.pull(transport=FakeNotion({"knowledge": [_page("MW-K-007", "Freeform development", "Explore first.",
                                                      "Reported", "Active", "Ideation")]}), cache=tmp_path)
    monkeypatch.setattr(knowledge, "ROOT", tmp_path)
    assert "[reported] Freeform development" in knowledge.brief("founder")


def test_sources_come_from_the_environment_and_fail_clearly_when_unset(tmp_path, monkeypatch):
    assert ns.sources() == {"knowledge": KNOWLEDGE_DS, "decisions": DECISIONS_DS}
    monkeypatch.setenv("STUDIO_NOTION_SOURCES", "knowledge=a, decisions=b")
    assert ns.sources() == {"knowledge": "a", "decisions": "b"}
    for var in ("STUDIO_NOTION_SOURCES", "STUDIO_NOTION_KNOWLEDGE_DS", "STUDIO_NOTION_DECISIONS_DS"):
        monkeypatch.delenv(var)
    with pytest.raises(ns.NotionNotConfigured, match="STUDIO_NOTION_KNOWLEDGE_DS"):
        ns.sources()
    rep = ns.pull(transport=FakeNotion({}), cache=tmp_path)
    assert not rep["ok"] and "NotionNotConfigured" in rep["error"]
    assert ns.refresh_if_stale(max_age_h=0, transport=FakeNotion({}), cache=tmp_path) is None
