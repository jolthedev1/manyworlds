import numpy as np

from studio.editorial.cut_qc import content_score, ghosting, short_shots, silent_tail


def test_blank_page_scores_low_and_a_diagram_scores_high():
    blank = np.full((270, 480, 3), 220, np.uint8)
    blank[20:40, 20:200] = 40                     # a title and nothing else
    chart = blank.copy()
    for k in range(8):
        chart[80 + 20 * k:90 + 20 * k, 40:40 + 50 * k] = 60
    chart[60:260:4, 300:460] = 30
    assert content_score(blank) < 0.018 < content_score(chart)


def test_short_shots_flag_only_kinds_with_a_reading_time():
    f = short_shots([("y1981", "graphic", 1.8), ("notplane", "wan", 0.9), ("swept", "evidence", 6.0)])
    assert [x.detail.split()[0] for x in f] == ["y1981"]


def test_a_declared_punch_may_be_brief_but_not_a_flash():
    f = short_shots([("number", "punch", 1.6), ("flash", "punch", 0.6)])
    assert [x.detail.split()[0] for x in f] == ["flash"]


def test_silent_tail_is_caught_and_music_tail_passes():
    r = 8000
    vo = np.concatenate([0.3 * np.sin(np.arange(3 * r)), np.zeros(4 * r)]).astype(np.float32)
    assert silent_tail(vo, r)
    vo[-4 * r:] = 0.05 * np.sin(np.arange(4 * r))
    assert not silent_tail(vo, r)


def test_blended_slow_motion_reads_as_ghosting_and_native_motion_does_not():
    rng = np.random.default_rng(0)
    keys = [rng.integers(0, 255, (60, 80)).astype(np.float32) for _ in range(6)]
    blended = []
    for a, b in zip(keys, keys[1:]):
        blended += [a, (a + b) / 2]
    native = keys
    assert ghosting(blended) > 0.3
    assert ghosting(native) < 0.1


def test_number_props_accept_pop_counting():
    from studio.schemas.graphics import BarChartProps, BigNumberProps
    assert BigNumberProps.model_validate({"value": 21.9, "label": "x", "count": "pop"}).count == "pop"
    assert BarChartProps.model_validate({"bars": [{"label": "a", "value": 1}], "count": "pop"}).count == "pop"
