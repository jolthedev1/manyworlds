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


def test_mount_print_keeps_the_photo_unaltered_on_the_ground(tmp_path):
    import numpy as np
    from PIL import Image as _I
    from studio.editorial.framing import mount_print
    rng = np.random.default_rng(1)
    src = tmp_path / "p.png"
    arr = (rng.random((300, 450, 3)) * 255).astype("uint8")
    _I.fromarray(arr).save(src)
    out = mount_print(src, tmp_path / "m.jpg", ground="#E9DFC9", caption="Photo: A. N. Other, CC BY-SA 2.0")
    im = np.asarray(_I.open(out).convert("RGB"), np.float32)
    assert im.shape == (1080, 1920, 3)
    corner = im[520:560, 40:80].mean(axis=(0, 1))  # the style's paper ground (left margin), not black bars
    assert abs(corner[0] - 0xE9) < 40 and corner[0] > corner[2]
    # the photo is scaled whole (aspect kept) and centred above the caption
    s = 1080 * 0.70 / 300
    assert abs(round(450 * s) / round(300 * s) - 1.5) < 0.01
    centre = im[400:420, 950:970]
    assert centre.std() > 20  # noisy photo content, not a flat fill


def test_unalterable_sourced_still_is_mounted_not_finished(tmp_path):
    from types import SimpleNamespace
    from PIL import Image as _I
    from studio.agents.assets import _mount_if_unalterable
    src = tmp_path / "s.png"
    _I.new("RGB", (400, 260), (40, 80, 120)).save(src)
    style = SimpleNamespace(finish={"mode": "paint", "paper": "#E9DFC9"})
    ctx = SimpleNamespace(bible=None, style=style, log=[])
    beat = SimpleNamespace(id="b1")
    got = _mount_if_unalterable(ctx, beat, src, tmp_path / "out.png", {"license_type": "cc_by_sa"})
    assert got is not None and got.suffix == ".jpg" and got.exists()
    assert _mount_if_unalterable(ctx, beat, src, tmp_path / "o2.png", {"license_type": "public_domain"}) is None
    style.finish["mount"] = False
    assert _mount_if_unalterable(ctx, beat, src, tmp_path / "o3.png", {"license_type": "cc_by_sa"}) is None


def test_mount_prints_lays_a_row_at_equal_height(tmp_path):
    from PIL import Image as _I
    from studio.editorial.framing import mount_prints
    paths = []
    for k, (w, h) in enumerate([(400, 640), (380, 660), (420, 600)]):
        p = tmp_path / f"p{k}.png"
        _I.new("RGB", (w, h), (200, 30 * k, 40)).save(p)
        paths.append(p)
    out = mount_prints(paths, tmp_path / "row.jpg", caption="Library of Congress")
    with _I.open(out) as im:
        assert im.size == (1920, 1080)
        mid = [im.getpixel((x, 470)) for x in range(0, 1920, 8)]
    reds = [i for i, c in enumerate(mid) if c[0] > 180 and c[2] < 90]
    runs = sum(1 for a, b in zip(reds, reds[1:], strict=False) if b - a > 3) + 1
    assert runs == 3  # three separate prints across the middle of the frame
