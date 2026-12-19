"""QC truth set: the salad_back test film's QC findings, each labelled real or false by eye, and the defects seen on
screen that no check flagged (tests/fixtures/qc_truth_salad_back.json; numbers, ids and labels only).

The pixel verdicts (empty_graphic, blank_entry, blank_cut, graphic_fill, skinny_bars, darkspace) are re-run offline
from the measurements the QC took on that film (and chapter_tag_twice from the plan's stage and label props), so a threshold or rule change is scored against what the eye saw:
precision (flagged beats that are real) and recall (real beats flagged). A check that cries wolf trains everyone to
ignore it and spends the planner's repair rounds on nothing; this keeps both honest.

Run `python tests/test_qc_truth.py` for the per-check table (the QC as first recorded on the film vs now).
"""
from __future__ import annotations

import json
from collections import defaultdict
from pathlib import Path

FIX = Path(__file__).parent / "fixtures" / "qc_truth_salad_back.json"
CHECKS = ("empty_graphic", "blank_entry", "blank_cut", "graphic_fill", "skinny_bars", "darkspace", "chapter_tag_twice")
# floors the pixel checks must hold on this film (the first recorded QC scored precision 0.00-0.57 on most of these)
MIN_PRECISION = 0.9
MIN_RECALL = 0.85


def load() -> dict:
    return json.loads(FIX.read_text())


def offline_verdicts(fx: dict) -> dict[str, set[str]]:
    """The current code's verdicts on the stored measurements: {check: flagged beat ids}."""
    from studio.editorial.cut_qc import clear_big_figures, entry_findings, graphic_layout_findings, is_empty_frame
    from studio.editorial.pixel_qc import darkspace_beat
    from studio.editorial.variety import load_rules
    M = fx["measure"]
    found: dict[str, set[str]] = defaultdict(set)
    for bid, (_t, edge, ink) in M["empty"].items():
        if is_empty_frame(edge, ink):
            found["empty_graphic"].add(bid)
    cuts: list = []
    for bid, e in M["entry"].items():
        for f in entry_findings(bid, [tuple(x) for x in e["series"]], e["settled"], e["t0"], hit=e["hit"],
                                lead=e.get("lead", 0.0), cuts=cuts, vs=e.get("vs")):
            found[f.check].add(bid)
    for f in cuts:
        found["blank_cut"].add(f.beat)
    for bid, m in M["layout"].items():
        metrics = {**m, "small_text": [], "bars": [tuple(b) for b in m.get("bars") or []]}
        for f in graphic_layout_findings({"id": bid, "graphic": fx["beats"][bid]}, metrics, m["t"]):
            found[f.check].add(bid)
    P = load_rules()["pixels"]
    dark = [f for bid, d in M["darkspace"].items()
            for f in darkspace_beat(bid, d["component"], d["move"], d["dur"], d["ink"], d["box"], d["t"], P)]
    for f in clear_big_figures(dark, M["layout"]):
        found[f.check].add(f.beat)
    from studio.editorial.plan_lint import chapter_tag_twice
    for f in chapter_tag_twice(fx["plan"], tag_stands_down=False):   # the stored film predates the tag standing down
        found[f.check].update(f.data["beats"])
    return found


def recorded_verdicts(fx: dict, key: str) -> dict[str, set[str]]:
    found: dict[str, set[str]] = defaultdict(set)
    for check, bid, _sev in fx[key]:
        found[check].add(bid)
    return found


def score(flagged: set[str], truth: dict) -> tuple[int, int, int, float, float]:
    """(tp, fp, fn, precision, recall); 'unsure' beats count neither way."""
    real, unsure = set(truth["real"]), set(truth["unsure"])
    f = flagged - unsure
    tp, fp, fn = len(f & real), len(f - real), len(real - flagged)
    prec = tp / (tp + fp) if tp + fp else 1.0
    rec = tp / (tp + fn) if tp + fn else 1.0
    return tp, fp, fn, prec, rec


def table(fx: dict) -> list[tuple]:
    now, first = offline_verdicts(fx), recorded_verdicts(fx, "findings_before")
    rows = []
    for c in CHECKS:
        rows.append((c, score(first.get(c, set()), fx["truth"][c]), score(now.get(c, set()), fx["truth"][c])))
    return rows


def test_every_pixel_check_is_precise_and_keeps_its_recall_on_the_truth_set():
    fx = load()
    bad = []
    for c, _before, (tp, fp, fn, p, r) in table(fx):
        if p < MIN_PRECISION or r < MIN_RECALL:
            bad.append(f"{c}: precision {p:.2f} recall {r:.2f} (tp {tp} fp {fp} fn {fn})")
    assert not bad, "; ".join(bad)


def test_the_wave1_false_positives_stay_fixed():
    """The five false findings the first QC of the film raised, by name."""
    fx = load()
    now = offline_verdicts(fx)
    assert {"u024", "u137"}.isdisjoint(now["empty_graphic"])          # big-type cards are not empty
    assert "u071" in now["empty_graphic"]                              # a defocused page over a bare rule is
    assert {"u061", "u079", "u091", "u107"}.isdisjoint(now["graphic_fill"])  # bleed figures, two-line cards
    assert "u106" not in now["skinny_bars"]                            # the title's M is not a bar
    assert {"u083", "u124", "u131"}.isdisjoint(now["blank_entry"])     # a stamp's line is up before its hit
    assert {"u001", "u067", "u076", "u097"}.isdisjoint(now["darkspace"])  # line-art diagrams span the frame
    assert {"u015", "u090", "u121", "u140"}.isdisjoint(now["blank_cut"])  # a designed dip is not a blank cut


def test_hero_cards_with_an_empty_cut_frame_are_caught():
    """blank_entry samples to 0.5 s and passes a card that fills fast; blank_cut owns its empty frame 0 (the
    Spotlight type cards and the photos that faded up from 0), one finding per beat, never both."""
    fx = load()
    now = offline_verdicts(fx)
    assert {"u004", "u016", "u134", "u002", "u005", "u037"} <= now["blank_cut"]
    assert not (now["blank_cut"] & now["blank_entry"])


def test_labels_cover_every_major_finding_of_the_first_qc():
    fx = load()
    labels = fx["labels"]
    pixel = set(CHECKS)
    unlabelled = []
    for check, bid, sev in fx["findings_before"]:
        if sev not in ("major", "critical") or check in pixel:
            continue
        if not any(k in labels for k in (f"{check}|{bid}", f"{check}|", f"{check}|*")):
            unlabelled.append(f"{check}|{bid}")
    assert not unlabelled, unlabelled
    assert fx["labels"]["number_sync|u097"] == "false"


def test_the_spine_state_names_are_not_numbers_on_screen():
    """salad_back u097 (state S6) was matched to 'four cents' through an element that enters at 'S4'."""
    from studio.editorial.cut_qc import screen_numbers, shown_numbers
    assert screen_numbers("S4 Q3 fit_s1") == [] and (8043.0, 8043.0) in screen_numbers("8,043 of 10,273")
    spec = {"states": [{"name": n} for n in ("S1", "S2", "S3", "S4", "S5", "S6")],
            "elements": [{"id": "contracts", "kind": "token", "text": "8,043", "enter": "S4", "exit": "S5"},
                         {"id": "paper", "kind": "counter", "text": "$136M", "enter": "S5", "exit": "S6"},
                         {"id": "fund", "kind": "token", "text": "RESCUE FUND", "enter": "S6", "value": 0.0}]}
    g = {"component": "spine_diagram", "props": {"state": "S6", "from_state": "S5", "spec": spec}}
    assert shown_numbers(g) == [(136e6, 136.0)]          # S5's counter is still leaving; S4's 8,043 is long gone
    g["props"].update(state="S4", from_state="S3")
    assert shown_numbers(g) == [(8043.0, 8043.0)]


if __name__ == "__main__":
    fx = load()
    print(f"{'check':14} {'first QC: tp fp fn  prec  rec':32} {'now: tp fp fn  prec  rec'}")
    for c, (a, b, cc, p, r), (a2, b2, c2, p2, r2) in table(fx):
        print(f"{c:14} {a:9d} {b:2d} {cc:2d}  {p:4.2f} {r:4.2f}          {a2:3d} {b2:2d} {c2:2d}  {p2:4.2f} {r2:4.2f}")


def test_cards_cut_in_before_they_are_drawn_are_caught_against_their_settled_frame():
    """The ink-share ratio passed a small card on ruled paper (the paper's own lines read a quarter of the card) and
    a route map whose frame and compass are up before the land draws; the cut-vs-settled measure catches them and
    still passes a number fading up on its card (u068) and a bleed figure rising from the bottom edge (u061/u079)."""
    fx = load()
    now = offline_verdicts(fx)
    paper_and_maps = {"u021", "u035", "u052", "u057", "u064", "u075", "u091", "u104", "u109", "u110", "u132",
                      "u135", "u142"}
    assert paper_and_maps <= now["blank_cut"]
    assert {"u068", "u061", "u079", "u011", "u060", "u113"}.isdisjoint(now["blank_cut"])


def test_two_chapter_labels_on_one_card_are_found_on_the_plan():
    fx = load()
    now = offline_verdicts(fx)["chapter_tag_twice"]
    assert {"u015", "u057", "u075", "u132", "u106", "u068", "u098", "u135"} <= now
    macro = {b for b, x in fx["beats"].items() if x["component"] == "macro_insert"}
    assert macro and not (now & macro)   # macro_insert takes a kicker and draws none: the tag alone
    assert "u155" not in now             # the closing run hides the tag
