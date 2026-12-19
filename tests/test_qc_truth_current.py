"""The checks built from the current-code replan of salad_back (tests/fixtures/qc_truth_salad_back.json "current"):
the caption pill painted over graphic glyphs (layout_qc.caption_cover_findings) and the box-only caption_collision
re-graded once glyphs say nothing is under the caption; plus the fixture's catalogue scored against the checks."""
import json
from pathlib import Path

from studio.editorial.cut_qc import Finding
from studio.editorial.layout_qc import caption_cover_findings, regrade_caption_collision

FX = Path(__file__).parent / "fixtures" / "qc_truth_salad_back.json"


def _geo(texts, hits, frame=10):
    occ = [{"name": "div", "kind": "box", "role": "graphic", "box": [0, 0, 1920, 1080]},
           {"name": "div", "kind": "box", "role": "caption", "box": [700, 900, 1200, 980]}]
    return {"height": 1080, "frames": {str(frame): {"texts": texts, "occluders": occ, "hits": hits}}}


def _t(text, px, role="graphic", opacity=1):
    return {"text": text, "px": px, "role": role, "opacity": opacity, "box": [0, 0, 1, 1]}


PLAN = {"fps": 30, "beats": [{"id": "u006", "start_frame": 0, "duration_frames": 30, "kind": "graphic",
                              "graphic": {"component": "doc_quote"}}]}


def test_caption_over_a_quote_line_is_major_and_over_a_few_source_glyphs_minor():
    quote = _geo([_t("Both firms were suspended on Nov. 20", 41), _t("NYT", 16)],
                 [{"text": 0, "by": 1, "chars": "v.20"}])
    (f,) = caption_cover_findings(PLAN, quote)
    assert (f.check, f.severity, f.beat) == ("caption_covers", "major", "u006")
    slip = _geo([_t("In Re Ira Haupt & Company 917", 16)], [{"text": 0, "by": 1, "chars": "917"}])
    assert [x.severity for x in caption_cover_findings(PLAN, slip)] == ["minor"]


def test_caption_cover_skips_figures_chrome_faded_text_and_non_caption_occluders():
    geo = _geo([_t("HAUPT", 577), _t("01 The Notice", 17, role="chrome"), _t("fading in", 41, opacity=0.1),
                _t("label", 30)],
               [{"text": 0, "by": 1, "chars": "HAUPT"}, {"text": 1, "by": 1, "chars": "01"},
                {"text": 2, "by": 1, "chars": "fading"}, {"text": 3, "by": 0, "chars": "label"}])
    assert caption_cover_findings(PLAN, geo) == []


def test_box_only_caption_collision_is_regraded_minor_unless_glyphs_are_covered():
    coll = [Finding("caption_collision", 1.0, 'the caption covers "BAYONNE"', "fix", "major", "u047"),
            Finding("caption_collision", 1.0, 'the caption covers "x"', "fix", "major", "u006")]
    covers = [Finding("caption_covers", 1.0, "d", "fix", "major", "u006")]
    got = {f.beat: f.severity for f in regrade_caption_collision(coll, covers)}
    assert got == {"u047": "minor", "u006": "major"}


def test_a_hero_the_pixels_misread_is_cleared_by_the_probed_figure_size():
    """u023: OCR and the ink blobs read a 795px '$8M' as 65px; the probe's own size clears it. A real small number
    (the probe agrees) stays."""
    from studio.editorial.cut_qc import clear_probed_heroes
    plan = {"fps": 30, "beats": [{"id": "u023", "start_frame": 0, "duration_frames": 30},
                                 {"id": "u099", "start_frame": 30, "duration_frames": 30}]}
    probe = {"height": 1080, "frames": {"20": [{"text": "$8M", "px": 795, "role": "graphic"},
                                               {"text": "about", "px": 47, "role": "graphic"}],
                                        "50": [{"text": "$4", "px": 120, "role": "graphic"},
                                               {"text": "02 Eight Million", "px": 900, "role": "chrome"}]}}
    found = [Finding("graphic_fill", 0.5, "the number stands 65px", "f", "major", "u023", {"hero_px": 65, "floor": 160}),
             Finding("graphic_fill", 1.5, "the number stands 80px", "f", "major", "u099", {"hero_px": 80, "floor": 160}),
             Finding("graphic_fill", 1.5, "the chart body covers 9%", "f", "major", "u099", {"body_share": 0.09})]
    assert [(f.beat, f.data) for f in clear_probed_heroes(found, plan, probe)] == [
        ("u099", {"hero_px": 80, "floor": 160}), ("u099", {"body_share": 0.09})]


# ------------------------------------------------------------------ the current-code catalogue against the checks

def _cur():
    return json.loads(FX.read_text())["current"]


def _truth(cur, cls, severities=("critical", "major", "minor")):
    return {b for e in cur["catalogue"] if e["class"] == cls and e["severity"] in severities for b in e["beats"]}


def _plan_checks(cur):
    from studio.editorial.plan_lint import card_words, chapter_tag_twice, repeated_cards
    got: dict[str, set] = {}
    for f in card_words(cur["plan"], [tuple(w) for w in cur["words"]]) + repeated_cards(cur["plan"]) \
            + chapter_tag_twice(cur["plan"]):
        for b in f.data.get("beats") or [f.beat]:
            got.setdefault(f.check, set()).add(b)
    return got


def test_the_plan_level_checks_score_on_the_current_code_catalogue():
    """card_fragment (P 14/15: u103 'ITS WAREHOUSING SUBSIDIARIES' reads as a label; R 11/13 of the major type-card
    and hero-sub fragments: u093 and u152 cut a verb's subject or a clause's verb, which no punctuation shows),
    quote_marks / quote_source / repeated_card exact, and macro_insert's undrawn chapter kicker found."""
    cur = _cur()
    got = _plan_checks(cur)
    frag = _truth(cur, "card_fragment")
    assert len(got["card_fragment"] & frag) >= 14 and got["card_fragment"] - frag <= {"u103"}
    major = _truth(cur, "card_fragment", ("major",))
    assert len(got["card_fragment"] & major) >= 11 and major - got["card_fragment"] <= {"u093", "u152"}
    for cls in ("quote_marks", "quote_source", "repeated_card", "quote_cut"):
        assert got[cls] == _truth(cur, cls), cls
    assert got["chapter_tag_twice"] == _truth(cur, "chapter_mark_lost")


def test_every_catch_the_catalogue_records_is_in_the_stored_verdicts():
    """caught_by names checks that flag the beat now: the plan-level ones re-scored here, the geometry, pixel and
    caption ones as stored (auto). A check that stops flagging one of them shows up as this test failing."""
    cur = _cur()
    plan_got = _plan_checks(cur)
    stored = {b: {c for c, _ in v} for b, v in cur["auto"].items()}
    missing = []
    for e in cur["catalogue"]:
        for chk in e["caught_by"]:
            hit = [b for b in e["beats"] if b in plan_got.get(chk, set()) or chk in stored.get(b, set())]
            if not hit:
                missing.append((e["class"], chk, e["beats"][:3]))
    assert not missing


def test_what_no_check_catches_yet_is_recorded_by_class():
    """The free checks this catalogue still asks for (see each entry's owner): the counts may only fall."""
    cur = _cur()
    open_ = {}
    for e in cur["catalogue"]:
        if not e["caught_by"] and e["severity"] in ("critical", "major"):
            open_[e["class"]] = open_.get(e["class"], 0) + len(e["beats"])
    assert sum(open_.values()) <= 17, open_   # of 51 major beats; 11 were caught before these checks, 34 now
    assert all(e["caught_by"] for e in cur["catalogue"] if e["severity"] == "critical")
