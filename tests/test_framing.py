"""Portrait and square photos are shown whole on a blurred plate instead of being rejected or cropped."""
import numpy as np
from PIL import Image

from studio.editorial.framing import frame_still, needs_framing
from studio.sourcing.rank import technical
from tests.test_sourcing import cand


def _photo(path, w, h):
    rng = np.random.default_rng(1)
    a = rng.integers(0, 255, (h, w, 3), dtype=np.uint8)
    a[:, :, 0] = 220  # a red-dominant photo
    Image.fromarray(a).save(path)
    return path


def test_which_shapes_are_framed():
    assert needs_framing(1000, 1400) and needs_framing(1200, 1200) and needs_framing(1024, 800)
    assert not needs_framing(1920, 1080) and not needs_framing(1600, 1200) and not needs_framing(None, 900)


def test_framed_plate_is_16x9_with_the_whole_photo_centred(tmp_path):
    out = frame_still(_photo(tmp_path / "p.jpg", 900, 1300), tmp_path / "plate.jpg")
    im = np.asarray(Image.open(out).convert("RGB")).astype(int)
    assert im.shape == (1080, 1920, 3)
    mid, edge = im[540, 960], im[540, 40]
    assert mid[0] > 180  # the photo itself, full strength, in the centre
    assert edge.sum() < mid.sum() * 0.75  # the sides are the darkened, blurred copy


def test_portrait_photos_are_judged_by_height_and_portrait_video_is_still_rejected(tmp_path):
    from studio.sourcing.models import MediaKind
    prev = _photo(tmp_path / "prev.jpg", 560, 800)
    tall = cand("1", "portrait of an airline founder").model_copy(update={"width": 1200, "height": 1700})
    short = cand("2", "small portrait").model_copy(update={"width": 500, "height": 700})
    video = cand("3", "vertical video").model_copy(update={"width": 1440, "height": 2560, "kind": MediaKind.video})
    assert technical(tall, prev, [])[1] is None
    assert "px tall" in technical(short, prev, [])[1]
    assert technical(video, prev, [])[1] == "portrait"
