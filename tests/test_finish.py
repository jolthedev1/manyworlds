"""v2.1 finishing pass: one printed batch across archive and generated stills."""

import cv2
import numpy as np

from studio.art.finish import Finish, apply_finish, finish_for, finish_still, may_finish, trim_margins
from studio.schemas.ledger import LicenseType


def _scan(h=400, w=300):
    """A busy 'engraving' block on a blank mount with a caption line under it."""
    rng = np.random.default_rng(1)
    img = np.full((h, w, 3), 235, np.uint8)
    img[40:300, 30:270] = (rng.random((260, 240, 1)) * 255).astype(np.uint8)
    img[350:356, 100:200] = 20  # caption, set apart by white space
    return img


def test_trim_margins_drops_mount_and_caption():
    out = trim_margins(_scan())
    h, w = out.shape[:2]
    assert 240 <= h <= 270 and 220 <= w <= 245


def test_trim_leaves_full_bleed_picture_alone():
    img = (np.random.default_rng(2).random((200, 300, 3)) * 255).astype(np.uint8)
    assert trim_margins(img).shape[0] >= 190


def test_engraving_maps_tones_to_ink_and_paper():
    img = np.zeros((64, 64, 3), np.uint8)
    img[:, 32:] = 255
    out = apply_finish(img, Finish(mode="engraving", texture=0.0, ink="#000000", paper="#F0E0C0", spot=None))
    dark, light = out[:, :16].mean(axis=(0, 1)), out[:, 48:].mean(axis=(0, 1))
    assert dark.mean() < 40
    assert light[2] > light[0]  # warm paper: red above blue (BGR)


def test_finish_is_deterministic_and_none_is_identity():
    img = (np.random.default_rng(3).random((48, 48, 3)) * 255).astype(np.uint8)
    f = Finish(mode="film", palette=["#B3362B", "#2F5D50"])
    assert np.array_equal(apply_finish(img, f), apply_finish(img, f))
    assert np.array_equal(apply_finish(img, Finish(mode="none")), img)


def test_licences_that_allow_changes():
    assert may_finish(LicenseType.public_domain) and may_finish("generated") and may_finish("cc_by")
    assert not may_finish(LicenseType.cc_by_sa)
    assert not may_finish(LicenseType.editorial)
    assert not may_finish("free_stock", ["No derivatives"])


def test_finish_for_reads_brand_then_style():
    class B:  # minimal stand-ins
        finish = {"mode": "engraving"}
    class Bible:
        brand = B()
    class Style:
        finish = {"mode": "film"}
    assert finish_for(Bible(), Style()).mode == "engraving"
    assert finish_for(None, Style()).mode == "film"
    assert finish_for(None, None) is None


def test_finish_still_sourced_mode_and_skip(tmp_path):
    src = tmp_path / "scan.jpg"
    cv2.imwrite(str(src), _scan())
    out = finish_still(src, tmp_path / "out.jpg", Finish(mode="paint", sourced="engraving"), sourced=True)
    assert out is not None and cv2.imread(str(out)).shape[0] < 400  # trimmed
    assert finish_still(src, tmp_path / "x.jpg", Finish(mode="paint", sourced="none"), sourced=True) is None


def test_business_fixture_has_engraved_ledger_finish():
    import json
    from pathlib import Path
    from studio.schemas.channel import ChannelBible
    bible = ChannelBible.model_validate(json.loads(Path("fixtures/channel_business.json").read_text()))
    f = finish_for(bible)
    assert f is not None and f.mode == "engraving" and f.spot == "#B3362B"
