"""salad_back QC findings cleared in the planner.

A directed script's sequence id ("Q3") is never put on screen as a chapter name.

salad_back: every card's kicker and pill, the comparison title (labels off) and the chapter chip read "Q2".."Q7",
the directed script's internal sequence keys. The chapter name is the architecture's sequence title."""
import json

from studio.planner.inputs import chapter_name, directed_sentences, sequence_titles


def _directed():
    return {"title": "T", "sentences": [
        {"id": "a", "vo": "The Exchange suspends Haupt.", "sequence": "Q1", "beat": "P01"},
        {"id": "b", "vo": "Haupt lends four dollars.", "sequence": "Q2", "beat": "P02"},
        {"id": "c", "vo": "The oil was never there.", "sequence": "Act Three", "beat": "P03"},
    ]}


WORDS = [(w, i * 0.4, i * 0.4 + 0.3) for i, w in enumerate(
    "The Exchange suspends Haupt. Haupt lends four dollars. The oil was never there.".split())]


def test_sequence_ids_are_not_chapter_names():
    sents, chapters = directed_sentences(_directed(), WORDS)
    assert [s.chapter_title for s in sents] == ["", "", "Act Three"]
    assert [c[1] for c in chapters] == ["", "", "Act Three"]


def test_architecture_titles_name_the_chapters():
    arch = {"sequences": [{"id": "Q1", "title": "The Notice"}, {"id": "Q2", "title": "Eight Million"}]}
    titles = sequence_titles(arch)
    sents, chapters = directed_sentences(_directed(), WORDS, titles)
    assert [s.chapter_title for s in sents] == ["The Notice", "Eight Million", "Act Three"]
    assert [c[1] for c in chapters] == ["The Notice", "Eight Million", "Act Three"]
    assert chapter_name("Q7") == "" and chapter_name("SEQ12") == "" and chapter_name("Q7", {"Q7": "The Last Hand"}) == "The Last Hand"
    assert sequence_titles(None) == {} and sequence_titles({"sequences": [{"id": "Q1"}]}) == {}


def test_captions_run_under_a_verbatim_document_read(tmp_path):
    """salad_back QC caption_gap (529 s, 562.9 s): the plan dropped every caption line under a doc pull that read
    four content words of its passage, leaving 3.2-3.5 s of narration uncaptioned."""
    from studio.planner.plan import realize
    from studio.run.contracts import ShotPlan
    sp = ShotPlan.model_validate({
        "shots": [{"id": "u001", "start": 0.0, "end": 4.0, "move": "doc_pull", "component": "doc_quote", "kind": "graphic",
                   "props": {"text": "the Exchange and the banks entered into an agreement", "highlight": "the Exchange", "source": "Court record"},
                   "captions_off": [0.2, 3.6]}],
        "duration_s": 4.0, "video_id": "t",
        "captions": [{"text": "the Exchange and the", "words": [["the", 0.2, 0.4], ["Exchange", 0.4, 0.9], ["and", 0.9, 1.0], ["the", 1.0, 1.1]]},
                     {"text": "banks make an arrangement.", "words": [["banks", 1.2, 1.7], ["make", 1.8, 2.2], ["an", 2.3, 2.4], ["arrangement.", 2.4, 3.6]]}]})
    rp = realize(sp, tmp_path / "public", dry=True)
    assert [c.text for c in rp.captions] == ["the Exchange and the", "banks make an arrangement."]
