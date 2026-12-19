"""OCR misreads in quoted documents (studio/editorial/ocr.py): found by the plan lint, dropped by the planner."""
from studio.editorial.ocr import garbles
from studio.editorial.plan_lint import card_words
from studio.planner.inputs import _keep_quotes

SALAD_U009 = ("Mr. McLarney described how le would take weekly inventories of the oil tanks at Bayonne. "
              "He said the inventories were usually made on Fridays")


def test_the_misreads_ocr_makes_are_found():
    assert garbles(SALAD_U009) == ["le"]
    assert garbles("tlie receipts wbich were issued aud o1l in the inven- tories") == [
        "tlie", "wbich", "aud", "o1l", "inven- tories"]


def test_clean_text_names_and_figures_pass():
    for ok in ("Le Monde reported the suspension on Nov. 20.", "He said the 1960s tanks held $6M of oil.",
               "The 10-K lists 8,043 receipts; Haupt's capital fell.", "a well-known, long-term loan"):
        assert garbles(ok) == [], ok


def test_a_garbled_passage_is_not_kept_as_a_quote():
    clean = "He said the inventories were usually made on Fridays."
    assert _keep_quotes([SALAD_U009, clean]) == [clean]


def test_plan_lint_flags_a_garbled_doc_quote():
    beat = {"id": "u009", "kind": "graphic", "start_frame": 0, "end_frame": 90,
            "graphic": {"component": "doc_quote", "props": {"text": SALAD_U009 + ".", "source": "The New York Times"}}}
    got = [(f.beat, f.check, f.severity) for f in card_words({"fps": 30, "beats": [beat]})]
    assert ("u009", "quote_garbled", "major") in got
