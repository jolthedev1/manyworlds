"""era_mismatch (studio/editorial/era_qc.py): placed pictures whose era evidence contradicts the film's era."""
import json
from pathlib import Path

import numpy as np
from PIL import Image

from studio.editorial import era_qc as Q

ERA = (1963, 1963)


def _row(file, **kw):
    base = {"file": file, "title": "Floor of the New York Stock Exchange", "date": "1963-01-01", "year": 1963,
            "tags": ["film negatives"], "provider": "loc", "provider_id": "2003673967"}
    return {**base, **kw}


def _plan(*beats):
    return {"fps": 30, "beats": list(beats)}


def _img_beat(bid, src, start=0):
    return {"id": bid, "start_frame": start, "kind": "image", "src": src, "graphic": None}


def _prop_beat(bid, src, pill, start=0):
    return {"id": bid, "start_frame": start, "kind": "graphic", "src": None,
            "graphic": {"component": "photo_prop", "props": {"src": src, "pill": pill}}}


def test_a_digital_photograph_in_a_1963_film_is_critical():
    rows = [_row("16_tx-soybeans_vast_field_761671.jpg", title="Vast field of soybeans", date="2016-01-01", year=2016,
                 tags=["color", "digital photographs", "soybeans"])]
    f = Q.era_findings(_plan(_img_beat("u014", "stills/16_tx-soybeans_vast_field_761671.jpg", 2083)), None, rows, ERA)
    assert len(f) == 1 and f[0].check == "era_mismatch" and f[0].severity == "critical" and f[0].beat == "u014"
    assert f[0].at == round(2083 / 30, 2)


def test_a_year_on_screen_outside_the_window_is_flagged():
    rows = [_row("24_tx-cotton_gorskii_21610u_997ad6.jpg", title="Gorskii 21610u", date="2014-09-20 16:48:25",
                 year=2014, tags=["Cotton fields"], provider="wikimedia", provider_id="File:Gorskii 21610u.jpg")]
    f = Q.era_findings(_plan(_prop_beat("u010", "photos/24_tx-cotton_gorskii_21610u_997ad6.jpg", "2014")), None, rows, ERA)
    assert f and f[0].severity == "critical" and "2014" in f[0].detail


def test_period_pictures_pass():
    rows = [_row("01_x-stock-exchange_floor_018b89.jpg"),
            _row("21_tx-wall-street_banks_74cd2a.jpg", title="N.Y. BANKS make move", date="1971-01-01", year=1971,
                 era=[1963, 1963], era_window=[1948, 1971]),
            _row("09_tx-oil-tanks_gladstone_98215f.jpg", title="Oil Tanks, Gladstone", provider="wikimedia",
                 date="1963date QS:P571,+1963-00-00T00:00:00Z/9", tags=["1963 in Queensland", "Oil tanks"])]
    plan = _plan(_prop_beat("u002", "photos/01_x-stock-exchange_floor_018b89.jpg", "1963"),
                 _prop_beat("u005", "photos/21_tx-wall-street_banks_74cd2a.jpg", "1971"),
                 _img_beat("u044", "prints/09_tx-oil-tanks_gladstone_98215f.jpg"))
    assert Q.era_findings(plan, None, rows, ERA) == []


def test_severity_grades_by_distance_from_the_window():
    near = _row("a_111111.jpg", title="Bayonne aerial", date="1974-06-01", year=1974, era=[1963, 1963],
                era_window=[1948, 1973])
    far = _row("b_222222.jpg", title="Bayonne port", date="2017-06-01", year=2017, era=[1963, 1963],
               era_window=[1948, 1973])
    got = {f.beat: f.severity for f in Q.era_findings(_plan(_img_beat("n", "prints/a_111111.jpg"),
                                                            _img_beat("f", "prints/b_222222.jpg")), None, [near, far], ERA)}
    assert got == {"n": "major", "f": "critical"}


def test_undated_colour_is_minor_and_undated_bw_says_nothing(tmp_path: Path):
    colour = np.zeros((64, 64, 3), np.uint8)
    colour[..., 1] = 200
    colour[..., 2] = 40
    Image.fromarray(colour).save(tmp_path / "c_333333.jpg")
    Image.fromarray(np.full((64, 64, 3), 128, np.uint8)).save(tmp_path / "g_444444.jpg")
    rows = [_row("c_333333.jpg", title="Field", date=None, year=None, tags=[]),
            _row("g_444444.jpg", title="Street", date=None, year=None, tags=[])]
    f = Q.era_findings(_plan(_img_beat("c", "c_333333.jpg"), _img_beat("g", "g_444444.jpg")), tmp_path, rows, ERA)
    assert [(x.beat, x.severity) for x in f] == [("c", "minor")]


def test_one_finding_per_picture_and_unknown_files_are_skipped():
    rows = [_row("s_555555.jpg", title="Cotton field", date="2016", year=2016, tags=["digital photographs"])]
    plan = _plan(_img_beat("a", "stills/s_555555.jpg"), _img_beat("b", "prints/s_555555.jpg", 300),
                 _img_beat("c", "prints/unrelated.jpg", 600))
    assert [x.beat for x in Q.era_findings(plan, None, rows, ERA)] == ["a"]


def test_salad_back_film_flags_its_six_modern_pictures_and_no_period_one(tmp_path: Path):
    """The 1963 test film's placed assets as metadata (tests/fixtures/era_truth_salad.json, group "placed"):
    every picture labelled anachronistic by eye is flagged, no period or timeless one is."""
    truth = json.loads(Path("tests/fixtures/era_truth_salad.json").read_text())
    placed = [t for t in truth["items"] if t["group"] == "placed"]
    rows, beats = [], []
    for i, t in enumerate(placed):
        c = t["candidate"]
        name = f"{i:02d}_{i:06x}.jpg"
        rows.append({"file": name, "title": c["title"], "date": c["date"], "tags": c["tags"],
                     "provider": c["provider"], "provider_id": c["provider_id"], "description": c.get("description", ""),
                     "date_is_upload": c.get("date_is_upload", False), "year": t.get("year")})
        beats.append(_prop_beat(f"u{i:03d}", f"photos/{name}", t.get("pill", "")))
    flagged = {f.beat for f in Q.era_findings(_plan(*beats), None, rows, ERA)}
    want = {f"u{i:03d}" for i, t in enumerate(placed) if t["label"] == "anachronistic"}
    assert want and flagged == want


def test_film_era_comes_from_the_manifest_rows():
    assert Q.film_era_of_run(Path("/nonexistent"), [{"era": [1963, 1963]}, {"era": [1962, 1964]}]) == (1962, 1964)
    assert Q.film_era_of_run(Path("/nonexistent"), [{}]) is None
