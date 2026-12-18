from studio.captions import time_display_words


def test_numerals_take_the_time_of_the_spoken_number():
    spoken = [("About", 0.0, 0.3), ("twenty-two", 0.3, 0.8), ("billion", 0.8, 1.2), ("dollars.", 1.2, 1.6)]
    out = time_display_words(["About", "$22", "billion."], spoken)
    assert [w for w, *_ in out] == ["About", "$22", "billion."]
    assert out[0][1:] == (0.0, 0.3)
    assert abs(out[1][1] - 0.3) < 1e-9 and out[2][2] == 1.6   # the replaced run keeps its span
    assert all(a[2] <= b[1] + 1e-9 for a, b in zip(out, out[1:], strict=False))   # in order, no overlap
