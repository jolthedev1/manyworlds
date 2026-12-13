import sqlite3

import numpy as np
import pytest
from PIL import Image

from studio import thumbnail_render as tr
from studio import verified_data as vd
from studio.db import connect
from studio.ledger import RenderBlocked, RightsLedger
from studio.providers.local import PlaceholderImageProvider
from studio.schemas.ledger import LedgerEntry, LicenseType
from studio.schemas.packaging import ThumbConcept
from studio.schemas.property import ThumbnailGrammar

G = ThumbnailGrammar(text_colour="#F4EFE6", highlight_colour="#E8B04A", ground="#14161A", font="Inter")


def concept(cid, route, text="", **kw):
    return ThumbConcept(id=cid, archetype="A01", proposition="p", title="The airline that was really a bank",
                        thumbnail_text=text, visual="a single boarding pass under a desk lamp", asset_route=route,
                        delivers_in_cut="s3", **kw)


@pytest.fixture
def ledger(tmp_path):
    return RightsLedger(connect(tmp_path / "db.sqlite"))


def photo(tmp_path, name="photo.png", rgba=False):
    a = np.zeros((600, 800, 4 if rgba else 3), np.uint8)
    a[..., 0], a[..., 2] = 40, 90
    a[150:520, 300:520, :3] = (230, 200, 160)
    if rgba:
        a[..., 3] = 0
        a[150:520, 300:520, 3] = 255
    p = tmp_path / name
    Image.fromarray(a).save(p)
    return p


def ledger_it(ledger, p):
    ledger.add(LedgerEntry(id=p.stem, video_id="v1", asset_uri=str(p), source_name="Wikimedia Commons",
                           source_url="https://commons.wikimedia.org/x", license_type=LicenseType.public_domain))


SERIES = [vd.DataPoint(value=v, period=str(2015 + i), unit="USD", source="SEC EDGAR", url="https://sec.gov",
                       label="Revenue") for i, v in enumerate([5e9, 5.2e9, 5.5e9, 5.6e9, 9.1e9, 9.4e9])]


def test_slate_renders_each_route_as_its_own_picture(tmp_path, ledger):
    subj = photo(tmp_path, "subject.png", rgba=True)
    pic = photo(tmp_path, "pledge.png")
    ledger_it(ledger, subj), ledger_it(ledger, pic)
    out = tmp_path / "thumbs"
    r = [tr.render_concept(concept("c1", "typographic", "$22 BILLION PLEDGE"), G, out, video_id="v1", ledger=ledger),
         tr.render_concept(concept("c2", "chart", "THE JUMP"), G, out, video_id="v1", ledger=ledger, series=SERIES),
         tr.render_concept(concept("c3", "isolated_composite", "COLLATERAL"), G, out, video_id="v1", ledger=ledger,
                           asset=subj),
         tr.render_concept(concept("c4", "generated", "MILES = MONEY"), G, out, video_id="v1", ledger=ledger,
                           images=PlaceholderImageProvider())]
    for x in r:
        assert Image.open(x.path).size == (1280, 720)
    assert "SEC EDGAR" in r[1].citation
    assert r[2].sources == ["subject"]
    tr.critique_renders(r, G)
    assert not [i for x in r for i in x.issues if i.check == "thumb.distinct"]
    owned = [e for e in ledger.for_video("v1") if e.license_type == LicenseType.owned]
    assert len(owned) == 3 and any("data SEC EDGAR" in e.notes for e in owned)


def test_unledgered_asset_is_blocked(tmp_path, ledger):
    with pytest.raises(RenderBlocked):
        tr.render_concept(concept("c1", "authentic_photo", "X"), G, tmp_path, video_id="v1", ledger=ledger,
                          asset=photo(tmp_path))


def test_likeness_and_text_in_image_never_rendered(tmp_path, ledger):
    with pytest.raises(RenderBlocked):
        tr.render_concept(concept("c1", "generated", real_person_likeness=True), G, tmp_path, video_id="v1",
                          ledger=ledger, images=PlaceholderImageProvider())


def test_same_photo_with_two_captions_is_flagged(tmp_path, ledger):
    pic = photo(tmp_path)
    ledger_it(ledger, pic)
    r = [tr.render_concept(concept(c, "authentic_photo", t), G, tmp_path / "o", video_id="v1", ledger=ledger, asset=pic)
         for c, t in (("c1", "PLEDGED"), ("c2", "BANKRUPT?"))]
    tr.critique_renders(r, G)
    assert any(i.check == "thumb.distinct" for i in r[1].issues)


def test_typographic_number_is_hero(tmp_path):
    p = tr.typographic(concept("c1", "typographic", "$22B PLEDGE"), G, tmp_path / "t.jpg")
    a = np.asarray(Image.open(p).convert("RGB")).astype(int)
    hl = np.array([0xE8, 0xB0, 0x4A])
    assert (np.abs(a - hl).sum(axis=2) < 60).mean() > 0.03  # the figure fills a real share of the frame


def test_generated_prompt_forbids_text_and_keeps_calm_side():
    s = tr.generated_prompt(concept("c1", "generated"), G)
    assert "No text" in s and "left third is calm" in s


def test_matte_gate_rejects_ground_planes_and_accepts_a_subject():
    m = np.zeros((90, 160), np.float32)
    m[60:, :] = 1  # a ground plane running off three edges
    assert tr.matte_problems(m)
    m = np.zeros((90, 160), np.float32)
    m[20:70, 50:110] = 1
    assert tr.matte_problems(m) == []


def test_render_slate_reports_blocked_concepts_instead_of_faking(tmp_path, ledger):
    from studio.schemas.packaging import PackagingSlate
    slate = PackagingSlate.model_construct(video_id="v1", concepts=[concept("c1", "typographic", "$22B"),
                                                                    concept("c2", "authentic_photo", "X")],
                                           shortlist=["c1", "c2"])
    done, blocked = tr.render_slate(slate, G, tmp_path, ledger=ledger)
    assert [r.concept_id for r in done] == ["c1"] and blocked[0].startswith("c2")
