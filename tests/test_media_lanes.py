import hashlib
import json

import pytest

from studio.db import connect
from studio.ledger import RightsLedger
from studio.sourcing import brokered
from studio.sourcing.http import request_key
from studio.sourcing.models import MediaKind
from studio.sourcing.sources.base import SourceUnavailable
from studio.sourcing.sources.storyblocks import StoryblocksApiSource, hmac_sign


@pytest.fixture
def ledger(tmp_path):
    return RightsLedger(connect(tmp_path / "db.sqlite"))


def line(inbox, name="SBV-1.mp4", data=b"clip", **kw):
    (inbox / name).write_bytes(data)
    return {"provider": "storyblocks", "access_route": "mcp:claude-code-connector", "provider_asset_id": name.split(".")[0],
            "source_url": f"https://www.storyblocks.com/video/stock/{name}", "media_kind": "video",
            "license_type": "stock_subscription", "license_detail": "Storyblocks Business License, via MCP",
            "licensee": "Studio Ltd", "terms_url": "https://www.storyblocks.com/license/business-license",
            "license_status": "confirmed", "retrieved_at": "2026-12-13T14:05:22Z", "file": name,
            "content_sha256": hashlib.sha256(data).hexdigest(), "beat_id": "b07", **kw}


def write(inbox, lines):
    (inbox / "handoff.jsonl").write_text("\n".join(json.dumps(x) for x in lines))


def test_brokered_ingest_ledgers_valid_files_and_rejects_the_rest(tmp_path, ledger):
    inbox = tmp_path / "inbox"
    inbox.mkdir()
    good = line(inbox, is_editorial=True)
    bad_hash = line(inbox, "SBV-2.mp4") | {"content_sha256": "0" * 64}
    runtime = line(inbox, "SBV-3.mp4", b"x", access_route="mcp:runtime-client")
    lead = line(inbox, "SBV-4.mp4", b"y", license_status="lead")
    no_licensee = {k: v for k, v in line(inbox, "SBV-5.mp4", b"z").items() if k != "licensee"}
    write(inbox, [good, bad_hash, runtime, lead, no_licensee])
    entries, rejected = brokered.ingest(inbox, ledger, "v1")
    assert [e.provider_asset_id for e in entries] == ["SBV-1"]
    e = entries[0]
    assert e.licensee == "Studio Ltd" and e.access_route == "mcp:claude-code-connector" and e.verified
    assert any("editorial" in r for r in e.restrictions)
    joined = " | ".join(rejected)
    assert "sha256 mismatch" in joined and "not permitted" in joined and "only confirmed" in joined and "invalid" in joined
    again, _ = brokered.ingest(inbox, ledger, "v1")
    assert again == []  # idempotent
    assert brokered.unused_ratio(ledger, "v1", set()) == 1.0
    assert brokered.unused_ratio(ledger, "v1", {e.asset_uri}) == 0.0


def test_handoff_cannot_point_outside_the_inbox(tmp_path, ledger):
    inbox = tmp_path / "inbox"
    inbox.mkdir()
    (tmp_path / "secret.txt").write_bytes(b"s")
    x = line(inbox) | {"file": "../secret.txt", "content_sha256": hashlib.sha256(b"s").hexdigest()}
    write(inbox, [x])
    assert brokered.ingest(inbox, ledger, "v1")[0] == []


def test_hmac_reference_signature():
    import hmac as h
    want = h.new(b"priv1700000000", b"/api/v2/videos/search", hashlib.sha256).hexdigest()
    assert hmac_sign("priv", 1700000000, "/api/v2/videos/search") == want


def test_storyblocks_gated_and_signed_params_never_in_cache_key(monkeypatch):
    for k in ("STUDIO_ALLOW_PAID_SOURCES", "STORYBLOCKS_RELAY_URL", "STORYBLOCKS_PROJECT_ID", "STORYBLOCKS_USER_ID"):
        monkeypatch.delenv(k, raising=False)
    with pytest.raises(SourceUnavailable, match="STORYBLOCKS_RELAY_URL"):
        StoryblocksApiSource()
    assert request_key("https://r/x", {"q": 1, "HMAC": "a", "EXPIRES": 1}) == request_key("https://r/x", {"q": 1, "HMAC": "b", "EXPIRES": 2})


class FakeHttp:
    def __init__(self):
        self.calls = []

    def get_json(self, url, params=None, headers=None):
        self.calls.append((url, params))
        if "/download/" in url:
            return {"MP4_HD": "https://cdn.example/clip.mp4?sig=1", "expires": 1}
        return {"results": [{"id": 338712345, "title": "Contactless payment close-up", "keywords": ["card", "cafe"],
                             "thumbnail_url": "https://cdn.example/t.jpg", "duration": 14.2, "is_editorial": True,
                             "has_talent_released": False}]}


def test_storyblocks_search_and_download_go_through_relay(monkeypatch):
    monkeypatch.setenv("STUDIO_ALLOW_PAID_SOURCES", "1")
    monkeypatch.setenv("STORYBLOCKS_RELAY_URL", "https://relay.example")
    monkeypatch.setenv("STORYBLOCKS_PROJECT_ID", "manyworlds")
    monkeypatch.setenv("STORYBLOCKS_USER_ID", "channel-business")
    src, http = StoryblocksApiSource(), FakeHttp()
    [c] = src.search(http, "card payment", MediaKind.video)
    assert c.provider_id == "338712345" and len(c.restrictions) == 2
    assert http.calls[0][0] == "https://relay.example/api/v2/videos/search"
    assert http.calls[0][1]["user_id"] == "channel-business" and "APIKEY" not in http.calls[0][1]
    assert src.resolve_download(http, c) == "https://cdn.example/clip.mp4?sig=1"
    assert http.calls[1][0].endswith("/stock-item/download/338712345")


def test_work_order_asks_only_for_real_media_beats(tmp_path):
    from tests.test_sourcing import mixed_shotlist
    sl = mixed_shotlist(["stock", "ai_still", "editorial", "motion_graphic"])
    sl.beats[0].shot.search = ["boeing 737 assembly line"]
    brokered.write_work_order(sl, "v1", tmp_path)
    wo = json.loads((tmp_path / "request.json").read_text())
    assert [b["beat_id"] for b in wo["beats"]] == ["b0", "b2"] and wo["max_clips"] == 2
    assert wo["beats"][0]["searches"][0] == "boeing 737 assembly line"
    assert wo["beats"][0]["seconds"] > sl.beats[0].duration  # headroom to pick the best window
    md = (tmp_path / "WORK_ORDER.md").read_text()
    assert "ONE clip per beat" in md and "content_sha256" in md and "b2" in md


def test_brokered_footage_is_cut_into_its_beat_with_its_licence(tmp_path, ledger, monkeypatch):
    import subprocess
    from studio.agents.assets import AssetContext, produce_assets
    from studio.agents.router import route
    from studio.costlog import CostLog
    from studio.run.jobqueue import JobQueue
    from studio.providers.local import PlaceholderImageProvider
    from tests.test_sourcing import BIBLE, mixed_shotlist
    sl = mixed_shotlist(["stock", "motion_graphic"])
    sl.beats[1].shot.backdrop = None
    inbox = tmp_path / "inbox" / "v1"
    inbox.mkdir(parents=True)
    clip = inbox / "SBV-9.mp4"
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-f", "lavfi", "-i", "testsrc=size=1280x720:rate=30",
                    "-t", "6", "-pix_fmt", "yuv420p", str(clip)], check=True)
    write(inbox, [line(inbox, "SBV-9.mp4", clip.read_bytes(), beat_id="b0"),
                  line(inbox, "SBV-8.mp4", b"x", beat_id="b0", license_status="pending")])
    monkeypatch.setenv("STUDIO_INBOX", str(tmp_path / "inbox"))
    placed, rejected = brokered.collect("v1", ledger)
    assert list(placed) == ["b0"] and len(rejected) == 1 and "confirmed" in rejected[0]
    conn = connect(tmp_path / "jobs.sqlite")
    ctx = AssetContext(video_id="v1", shotlist=sl, bible=BIBLE, workdir=tmp_path / "assets", images=PlaceholderImageProvider(),
                       video=None, ledger=ledger, costs=CostLog(conn), libraries=[], sourcing=None, brokered=placed)
    plan = route(sl, budget_usd=5, still_usd=0.0, i2v_usd_per_s=0, i2v_available=False)
    out = produce_assets(ctx, plan, JobQueue(conn))
    a = out.beats[0].asset
    assert a.uri.endswith("b0.mp4") and "storyblocks" in (a.why or "")
    cut = next(e for e in ledger.for_video("v1") if e.id == a.ledger_id)
    assert cut.license_type.value == "stock_subscription" and cut.licensee == "Studio Ltd"
    assert cut.notes.startswith(f"cut from ledger {placed['b0'].id}")
    assert ledger.check(out) == []
    assert brokered.unused_ratio(ledger, "v1", {a.uri}) == 0.0  # the inbox original counts as used via its cut


def test_owner_downloads_from_the_vendor_site_are_a_standalone_route(tmp_path, ledger, monkeypatch):
    inbox = tmp_path / "inbox" / "v1"
    inbox.mkdir(parents=True)
    write(inbox, [line(inbox, "SBV-5.mp4", b"clip5", access_route="web:subscriber-download"),
                  line(inbox, "SBV-6.mp4", b"clip6", access_route="api:scraped")])
    monkeypatch.setenv("STUDIO_INBOX", str(tmp_path / "inbox"))
    placed, rejected = brokered.collect("v1", ledger)
    assert placed["b07"].access_route == "web:subscriber-download"
    assert len(rejected) == 1 and "not permitted" in rejected[0]


def test_owner_adds_a_download_with_one_command(tmp_path, ledger, monkeypatch):
    monkeypatch.setenv("STUDIO_INBOX", str(tmp_path / "inbox"))
    clip = tmp_path / "Downloads" / "airport-at-dawn.mp4"
    clip.parent.mkdir()
    clip.write_bytes(b"real clip bytes")
    brokered.main(["add", "v1", str(clip), "--beat", "c01", "--asset-id", "SBV-338", "--url",
                   "https://www.storyblocks.com/video/stock/airport-at-dawn", "--licensee", "Studio Ltd"])
    placed, rejected = brokered.collect("v1", ledger)
    assert rejected == [] and placed["c01"].access_route == "web:subscriber-download"
    e = placed["c01"]
    assert e.license_type.value == "stock_subscription" and e.licensee == "Studio Ltd"
    assert e.asset_uri.endswith("storyblocks-SBV-338.mp4") and e.content_sha256
