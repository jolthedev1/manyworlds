"""Needs from a v4 story's architecture, so a new topic sources real pictures with no hand-written needs file."""
import json

from studio.sourcing.needs_from_story import institutions, needs_from_architecture, wikidata_person_check

ARCH = {
    "logline": "A buyer, an airline and a promise of forever.",
    "characters": [
        {"name": "Robert Crandall", "aliases": ["Crandall"], "role": "supporting", "facts": ["F04"]},
        {"name": "Steven Rothstein", "aliases": ["Rothstein"], "role": "protagonist", "facts": ["F15"]},
    ],
    "set_pieces": [
        {"id": "SP1", "where": "the contract on screen", "when": "1987", "object": "paragraph 12", "facts": ["F28"]},
        {"id": "SP3", "where": "London Heathrow check-in", "when": "July 30, 2008",
         "object": "hand-delivered revocation letter", "facts": ["F31"]},
    ],
}
DIRECTED = {"sentences": [
    {"id": "P01.s1", "beat": "P01", "vo": "In 1981 American Airlines needed cash.", "facts": ["F04"]},
    {"id": "P02.s1", "beat": "P02", "vo": "Crandall's team at American Airlines sold forever.", "facts": ["F04"]},
    {"id": "P03.s1", "beat": "P03", "vo": "Steven Rothstein bought one from American Airlines.", "facts": ["F15"]},
    {"id": "P04.s1", "beat": "P04", "vo": "At Heathrow, a letter crossed the counter.", "facts": ["F31"]},
]}


def test_set_pieces_give_dated_needs_and_staging_ideas_are_skipped():
    needs = {n.id: n for n in needs_from_architecture(ARCH, DIRECTED)}
    assert "SP-SP1" not in needs  # "on screen" is staging, not a place a camera stood
    sp = needs["SP-SP3"]
    assert sp.era == (2008, 2008) and "London Heathrow" in sp.entities and sp.beats == ["P04"]


def test_portraits_only_for_public_figures_and_none_without_a_check():
    assert not [n for n in needs_from_architecture(ARCH, DIRECTED) if n.use == "portrait"]
    needs = needs_from_architecture(ARCH, DIRECTED, person_check=lambda name: "Crandall.png" if "Crandall" in name else None)
    ports = [n for n in needs if n.use == "portrait"]
    assert [n.person for n in ports] == ["Robert Crandall"]
    assert ports[0].pins == ["wikimedia:File:Crandall.png"]  # the exact file, never a search by name
    assert ports[0].beats == ["P01", "P02"]


def test_a_failing_person_check_gives_no_portrait_rather_than_a_crash():
    def boom(name):
        raise OSError("down")
    assert not [n for n in needs_from_architecture(ARCH, DIRECTED, person_check=boom) if n.use == "portrait"]


def test_institutions_skip_people_and_sentence_initial_words():
    got = institutions(DIRECTED, {"rothstein", "steven rothstein", "crandall", "robert crandall"})
    assert got == ["American Airlines"]
    needs = {n.id: n for n in needs_from_architecture(ARCH, DIRECTED)}
    assert needs["X-AMERICAN-AIRLINES"].beats == ["P01", "P02", "P03"]


def test_wikidata_check_needs_exactly_one_human_with_an_image():
    img = "http://commons.wikimedia.org/wiki/Special:FilePath/Robert%20L.%20Crandall%2001.png"

    def fetch(people):
        def f(url):
            return json.dumps({"results": {"bindings": [{"p": {"value": p}, "img": {"value": img}} for p in people]}}).encode()
        return f
    assert wikidata_person_check(fetch(["Q1"]))("Robert Crandall") == "Robert L. Crandall 01.png"
    assert wikidata_person_check(fetch(["Q1", "Q1"]))("Robert Crandall")  # one human, two images
    assert wikidata_person_check(fetch([]))("A Private Person") is None
    assert wikidata_person_check(fetch(["Q1", "Q2"]))("John Smith") is None  # ambiguous: could be the wrong face
