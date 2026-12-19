"""Relevance of real pictures to their need (real_library.relevance, scene terms, one frame per shoot), measured on
the salad-oil truth set (tests/fixtures/era_relevance_salad.json): the gate-passing top candidates per need,
labelled by eye relevant / weak / wrong."""
import collections
import json
import random
from pathlib import Path

from studio.schemas.ledger import LicenseType
from studio.sourcing import real_library as rl
from studio.sourcing.models import LicenseStatus, MediaKind, SourceCandidate
from studio.sourcing.needs_from_story import scene_terms

ERA63 = (1963, 1963)


def _c(title, tags=(), description="", provider="loc", date="1960", query="", width=2000, height=1300):
    return SourceCandidate(provider=provider, provider_id=f"File:{title}.jpg" if provider == "wikimedia" else title[:20],
                           kind=MediaKind.photo, title=title, description=description, tags=list(tags),
                           page_url="https://example.org/p", date=date, query=query, width=width, height=height,
                           license_type=LicenseType.public_domain, license_status=LicenseStatus.lead,
                           extra={"mime": "image/jpeg"})


def test_scene_terms_are_the_set_pieces_own_words_beyond_its_place():
    assert scene_terms("Bayonne tank farm", "The weekly inventory sheet", ["Bayonne, New Jersey"], set()) == \
        ["tank", "farm", "inventory"]
    assert scene_terms("New York", "The fund arrangement", ["New York"], set()) == ["fund"]


def test_a_set_piece_refuses_a_picture_of_only_its_place():
    need = rl.Need(id="SP-SP4", brief="New York, After Haupt's collapse: The fund arrangement", entities=["New York"],
                   era=ERA63, era_slack=3, scene_terms=["fund"])
    assert rl.reject_reason(_c("[Bicycle craze, New York]", tags=["bicycles", "new york"], date="1963"), need) == \
        "not the scene (only its place)"
    tanks = rl.Need(id="SP-SP1", brief="Bayonne tank farm", entities=["Bayonne"], era=ERA63, era_slack=3,
                    scene_terms=["tank", "farm"])
    assert rl.reject_reason(_c("Oil storage tanks, Bayonne", tags=["bayonne"], date="1962"), tanks) is None


def test_texture_relevance_reads_what_the_picture_is_of():
    news = rl.Need(id="TX-NEWSPAPERS", brief="Newspapers", use="texture", terms=["newspaper", "newsstand"])
    of = rl.relevance(_c("[Man reading a newspaper]", tags=["reading"]), news)
    beside = rl.relevance(_c("[View of window display showing ceramic dishes with man reading newspaper behind glass]"),
                          news)
    filed = rl.relevance(_c("[Microfilm Reading Room]", tags=["newspapers"]), news)
    street = rl.relevance(_c("[Woman on the street reading a newspaper]", tags=["streets"]), news)
    alt = rl.relevance(_c("[Untitled photo, possibly related to: Man reading a newspaper]"), news)
    assert of == 1.0 and of > alt > street and of > beside and of > filed


def test_a_loc_keyword_query_is_not_the_records_own_words():
    nyse = rl.Need(id="X", brief="Stock Exchange", entities=["Stock Exchange"], era=ERA63)
    assert rl.relevance(_c("Wyoming Dude Ranch", query="Stock Exchange"), nyse) == 0.0
    assert rl.relevance(_c("Floor of the New York Stock Exchange", query="Stock Exchange"), nyse) == 1.0


def test_one_frame_per_shoot():
    a = _c("Irwin Union Bank & Trust Company, Columbus, Indiana, 1950-57. Interior")
    b = _c("Irwin Union Bank & Trust Company, Columbus, Indiana, 1950-54. Exterior")
    c = _c("[Untitled photo, possibly related to: Raking soybean hay, Lake Dick Project, Arkansas]")
    d = _c("Raking soybean hay, Lake Dick Project, Arkansas")
    assert rl.title_key(a) == rl.title_key(b) and rl.title_key(c) == rl.title_key(d)


# ------------------------------------------------------------------ the truth set

def _truth_candidate(t) -> SourceCandidate:
    c = t["candidate"]
    return SourceCandidate(provider=c["provider"], provider_id=c["provider_id"], kind=MediaKind.photo, title=c["title"],
                           description=c["description"], tags=c["tags"], page_url="x", date=c["date"],
                           query=c["query"] or "", width=c["width"], height=c["height"],
                           extra={"mime": "image/jpeg", **({"date_is_upload": True} if c["date_is_upload"] else {})},
                           license_type=LicenseType.public_domain, license_status=LicenseStatus.lead)


def shown(needs: dict, items: list[dict], *, draws: int = 100) -> collections.Counter:
    """Expected labels of what each need would show (its max_items, one frame per shoot), equal scores ordered at
    random."""
    by = collections.defaultdict(list)
    for t in items:
        by[t["need"]].append(t)
    rnd, out = random.Random(0), collections.Counter()
    for nid, ts in by.items():
        n = needs[nid]
        sc = [(round(rl.score(_truth_candidate(t), n), 4), t) for t in ts if not rl.reject_reason(_truth_candidate(t), n)]
        for _ in range(draws):
            order = sc[:]
            rnd.shuffle(order)
            order.sort(key=lambda x: -x[0])
            keys, got = set(), 0
            for _, t in order:
                k = rl.title_key(_truth_candidate(t))
                if got >= n.max_items or k in keys:
                    continue
                keys.add(k)
                got += 1
                out[t["label"]] += 1 / draws
    return out


def test_ranker_on_the_salad_oil_relevance_truth_set():
    """93 candidates over 13 needs. Measured when the fixture was made: before, precision@k 0.80 with 2.4 wrong
    pictures shown ("Automat" and "Bicycle craze" for the fund set piece, a shop window for newspapers); after,
    0.86 with none wrong (the fund set piece is left to a type card)."""
    from studio.sourcing.needs_from_story import needs_from_architecture
    arch = {"set_pieces": [{"id": "SP4", "where": "New York", "when": "After Haupt's collapse",
                            "object": "The fund arrangement"}], "characters": []}
    directed = {"sentences": [{"id": f"P1.{i}", "vo": v} for i, v in enumerate([
        "The Stock Exchange stepped in.", "The Stock Exchange paid.", "Newspapers ran it on Wall Street.",
        "A bank lent on it.", "Soybean oil futures fell on the Board of Trade.", "Cotton and soybean prices.",
        "A courthouse in Newark.", "An office in Bayonne, New Jersey.", "Bayonne, New Jersey tanks of oil.",
        "The stock exchange floor and its brokerage houses."])]}
    needs = {n.id: n for n in needs_from_architecture(arch, directed)}
    items = json.loads(Path("tests/fixtures/era_relevance_salad.json").read_text())["items"]
    for t in items:  # the needs this toy story yields stand in for the replay's; their max_items are the replay's
        needs.setdefault(t["need"], rl.Need(id=t["need"], brief=t["need"]))
    real = {"SP-SP4": 2, "X-STOCK-EXCHANGE": 2, "TX-BAYONNE": 4, "TX-STOCK-EXCHANGE-FLOOR": 6, "TX-BANK": 6,
            "TX-OIL-TANKS": 6, "TX-COMMODITY-FLOOR": 5, "TX-OFFICE": 3, "TX-COURTHOUSE": 3, "TX-NEWSPAPERS": 2,
            "TX-SOYBEANS": 2, "TX-WALL-STREET": 1, "TX-COTTON": 1}
    for k, v in real.items():
        needs[k].max_items = v
    got = shown(needs, items)
    total = got["relevant"] + got["weak"] + got["wrong"]
    assert got["wrong"] < 0.5 and got["relevant"] / total >= 0.84, got
