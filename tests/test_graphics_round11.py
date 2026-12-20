"""Round 11: card text quality (pronoun-led fragments, the double object of a two-object verb), stamp wording, the type
card's kicker, variety by treatment, carries only of the same figure, and a held-back spine part that empties its
side."""
from __future__ import annotations

from types import SimpleNamespace as NS

from studio.editorial.variety import Shot, back_to_back, load_rules
from studio.planner.inserts import card_phrases, clause_card, pronoun_led
from studio.planner.typecards import is_outcome, treat

EP02_U014 = "American had lost money the year before. Its new president, Bob Crandall,"
EP02_U095 = "which governed it, lets a contract hand one side that kind of power."
SALAD_U026 = "as collateral for its own borrowing. So a receipt from Bayonne"


def test_a_card_never_leads_with_a_pronoun_whose_antecedent_is_off_the_card():
    """'ITS NEW PRESIDENT' (ep02 u014), 'ITS OWN BORROWING' (salad_back u026): the possessive's antecedent is in the
    narration, so the card reads as a fragment. The line's clause stands in, or no card at all."""
    assert pronoun_led("ITS NEW PRESIDENT") and pronoun_led("Their lawyers") and pronoun_led("them all")
    assert not pronoun_led("HAUPT'S BORROWING FROM A BANK") and not pronoun_led("IT COULDN'T PRICE ITS WAY OUT")
    ps = card_phrases(EP02_U014, context="The pass was born in 1981, out of a money problem.")
    assert ps and not any(pronoun_led(p) for p in ps)
    assert clause_card(EP02_U014) == "American had lost money the year before"
    assert not any(pronoun_led(p) for p in card_phrases(SALAD_U026))
    for line in ("Its new president wanted cash.", "His lawyers sued the airline.", "Their receipts were forged."):
        assert not any(pronoun_led(p) for p in card_phrases(line)), line


def test_the_indirect_object_of_a_two_object_verb_is_no_card():
    """ep02 u095 'ONE SIDE THAT KIND OF POWER' of 'hand one side that kind of power': two objects back to back with
    their verb cut off. A relative clause after the same kind of verb ('a firm that owned tanks') still stands."""
    assert "one side that kind of power" not in [p.lower() for p in card_phrases(EP02_U095)]
    assert card_phrases("Haupt gave the banks those receipts.") == ["those receipts"]
    assert "a firm that owned tanks" in card_phrases("Allied sold Haupt a firm that owned tanks.")


def test_a_stamp_is_a_status_word_never_a_sentence():
    """A stamp reads like one: SUSPENDED, DENIED, PAID, VOID, UPHELD, a participle or a status word, alone or negated.
    'HE STOPPED' has a subject (typed or slab); 'A SUSPENDED FIRM' is a noun phrase."""
    for w in ("SUSPENDED", "DENIED", "PAID", "VOID", "UPHELD", "REVOKED", "NOT GUILTY"):
        assert is_outcome(w), w
    for w in ("HE STOPPED", "A SUSPENDED FIRM", "THE HOLE", "IT ENDED", "AMERICAN WON", "SPEED", "CASH TO GROW"):
        assert not is_outcome(w), w
    assert treat("HE STOPPED", "And then, one day, he stopped.", [])[0] != "stamp"
    assert treat("UPHELD", "The judge upheld it.", [])[0] == "stamp"


def test_a_figure_chapter_title_is_no_kicker_over_words():
    """salad_back's chapter 'Eight Million' set as the pill over 'ITS OWN BORROWING' read as the card's value."""
    from studio.planner.moves import card_pill
    assert card_pill(NS(chapter_title="Eight Million")) == ""
    assert card_pill(NS(chapter_title="The 1981 problem")) == ""
    assert card_pill(NS(chapter_title="The Hole")) == "The Hole"


def _shot(i, move, comp="hero_number", treatment=None, carry=False):
    R = load_rules()
    props = {"text": "X"} if move == "text_card" else {"value": 1}
    if treatment:
        props["treatment"] = treatment
    return Shot(f"b{i}", i * 4.0, i * 4.0 + 4.0, comp, move, R["_family_of"].get(move, "world"), "coded", False, carry,
                None, False, [0.0], [], "", None, "stage", props, [])


def test_variety_counts_a_treated_type_card_as_its_own_look():
    """variety_window and back_to_back see text_card:<treatment>: a typed card after a slab card is a different
    picture. Slab (and an untreated card) stays the plain text_card, so a figure card then a slab card is still back to
    back, as before."""
    R = load_rules()
    assert _shot(0, "text_card", treatment="typed").variant == "text_card:typed"
    assert _shot(0, "text_card", treatment="slab").variant == "text_card" == _shot(0, "text_card").variant
    assert _shot(0, "hero_ink").variant == "hero_ink"
    b2b = lambda *S: [f.beat for f in back_to_back(list(S), R)]  # noqa: E731
    assert b2b(_shot(0, "text_card", treatment="slab"), _shot(1, "text_card", treatment="typed")) == []
    assert b2b(_shot(0, "text_card", treatment="typed"), _shot(1, "text_card", treatment="typed")) == ["b1"]
    assert b2b(_shot(0, "text_card"), _shot(1, "text_card", treatment="slab")) == ["b1"]
    assert b2b(_shot(0, "hero_ink"), _shot(1, "text_card", treatment="slab")) == ["b1"]
    assert b2b(_shot(0, "hero_ink"), _shot(1, "text_card", treatment="stamp")) == []


def test_only_the_same_figure_carries():
    """kit-fix3 e1c106d hard-cuts a figure carried into a different one: the planner joins two figure cards only when
    they show one amount (value, scale, unit); else they are two cards back to back, which back_to_back flags."""
    from studio.planner.model import Figure
    from studio.planner.search import Planner, same_figure
    f = lambda v, u="$", sc=1.0: Figure(v, u, sc, "", "", 0, f"{u}{v}", "", 0.0, 1.0)  # noqa: E731
    card = lambda fig: NS(component="hero_number", figure=fig, move="hero_ink")  # noqa: E731
    assert same_figure(f(40), f(40)) and not same_figure(f(40), f(41)) and not same_figure(f(40), f(40, "%"))
    assert not same_figure(f(40, sc=1e6), f(40, sc=1e9))
    P = Planner.__new__(Planner)
    P.units = []          # no lines to read a pair from: a different figure is no join
    assert P._joinable(card(f(40)), card(f(40))) == "carry"
    assert P._joinable(card(f(40)), card(f(233509.93))) == ""
    R = load_rules()
    assert [x.beat for x in back_to_back([_shot(0, "hero_ink"), _shot(1, "hero_ink")], R)] == ["b1"]
    assert back_to_back([_shot(0, "hero_ink"), _shot(1, "hero_ink", carry=True)], R) == []


def test_a_held_back_part_that_carries_its_side_is_not_held_on_a_wide_hold(monkeypatch):
    """ep02 u090: S8's resting camera is framed to hold UPHELD; held back on a lit wide hold, the right margin went
    240 px -> 480 px and the kit called the shot lopsided. spine_hide_leans reads diagram_layout.shot_lean with and
    without the hold-back: a lean, or a side emptied (HIDE_EMPTIES), drops the hold; a frame that leans anyway, or a
    hold-back that changes nothing, does not."""
    import studio.planner.moves as M
    import studio.schemas.diagram_layout as DL
    monkeypatch.setattr(M, "_spine_compiled", lambda dm: (object(), dict))
    margins = lambda l, r: {"dx": 0.0, "margins": {"left": l, "right": r, "top": 100.0, "bottom": 20.0}}  # noqa: E731

    def case(hidden, shown):
        monkeypatch.setattr(DL, "shot_lean", lambda spec, p: hidden if p.get("hide") else shown)
        return M.spine_hide_leans(NS(), {"state": "S8", "light": ["vbrick"], "hide": ["upheld"]})

    assert case((False, margins(240, 480)), (False, margins(240, 240))) is True     # u090: the right third empties
    assert case((True, margins(240, 600)), (False, margins(240, 240))) is True      # the kit's own verdict
    assert case((False, margins(360, 280)), (False, margins(360, 280))) is False    # the part weighs nothing
    assert case((True, margins(240, 600)), (True, margins(240, 600))) is False      # leans anyway: not the hold-back
    assert M.spine_hide_leans(NS(), {"state": "S8", "light": ["vbrick"]}) is False   # nothing held back


def test_a_bare_object_cut_off_its_verb_gives_way_to_the_clause():
    """ep02 u014 fell back from 'ITS NEW PRESIDENT' to 'MONEY THE YEAR BEFORE', the object of 'had lost' without
    who lost it: a bare-noun object counts as cut (moves._object_cut), so the whole clause that ends on it is the card."""
    from studio.planner.moves import _object_cut
    assert _object_cut(EP02_U014, "money the year before")
    assert _object_cut("American had sold this man forever.", "this man forever")
    assert not _object_cut(EP02_U014, "the year before")              # a determiner opens a phrase of its own
    assert not _object_cut("Haupt's customers were holding accounts.", "Haupt's customers")


def test_the_fallback_title_is_a_whole_sentence_before_a_cut():
    """A line no move fits gets a plain card of its words: a whole sentence up to two lines before any cut (ep02
    u090 read 'Vroom says the money people paid him was mostly')."""
    from studio.planner.search import fallback_title
    t = fallback_title("Vroom says the money people paid him was mostly for his business advice.")
    assert t == "Vroom says the money people paid him was mostly for his business advice"


def test_a_signature_types_no_clause_whose_subject_was_cut():
    """ep02 u095's signature insert typed 'Lets a contract hand one side that kind of power.' (the law of Texas lets
    ...): a clause opening on its verb, its subject in the line before. The pen signs under the head alone."""
    from studio.planner.inserts import signature_lines
    assert signature_lines(EP02_U095, "CONTRACT") == ["CONTRACT"]
    lines = signature_lines("The written contract was the whole deal.", "CONTRACT")
    assert lines == ["CONTRACT", "The written contract was the whole deal."]


def test_each_part_of_a_spine_shot_lands_on_its_word(monkeypatch):
    """spine-comp 48ee62a: the renderer lands a word-timed change 4 frames after its word, so the planner passes a
    land targeted at each part the line names (diagram_layout.named_lands), next to the state's own land. A state
    change with no land of its own plays on the cut (ep02 u103 S8 > S9)."""
    import json
    from pathlib import Path

    import studio.planner.plan as P
    spec = json.loads(Path("examples/ep02_aairpass/forever_scale.diagram.json").read_text())
    monkeypatch.setattr(P, "build_captions", lambda inp: [{"words": [["and", 11.0, 11.2], ["Rothstein", 13.0, 13.4]]}])
    a = NS(component="spine_diagram", start=10.0, end=15.0, syncs=[{"event": "land", "target": None, "t": 10.5}],
           props={"state": "S3", "from_state": "S2", "from_focus": "all", "focus": "all", "spec": spec})
    b = NS(component="spine_diagram", start=20.0, end=24.0, syncs=[],
           props={"state": "S4", "from_state": "S3", "from_focus": "all", "focus": "all", "spec": spec})
    card = NS(component="hero_number", start=15.0, end=20.0, syncs=[], props={"text": "X"})
    assert P.name_spine_lands(NS(), [a, card, b]) >= 2
    ro = [y for y in a.syncs if y.get("target") == "name_rothstein"]
    assert ro and abs(ro[0]["t"] - 13.0) < 0.05, a.syncs          # Rothstein's name lands on "Rothstein"
    assert a.syncs[0] == {"event": "land", "target": None, "t": 10.5}   # the state's own land kept
    assert {"event": "land", "target": None, "t": 20.0} in b.syncs     # no land: the change plays on the cut
    assert card.syncs == []


def test_a_named_land_that_would_spoil_its_words_is_not_added():
    """A part nothing in the shot names, rippled in on the state's word while the narration names it 10 s on (ep02
    u022 EMPTY ANYWAY), reads to term_sync as a spoiler: the planner keeps its default timing instead."""
    import json
    from pathlib import Path

    from studio.editorial.variety import load_rules
    from studio.planner.plan import _spoils
    spec = json.loads(Path("examples/ep02_aairpass/forever_scale.diagram.json").read_text())
    R = load_rules()["sync"]
    y = {"frame": 30, "event": "land", "target": "empty_anyway"}
    later = [("the", 19.6, 19.8), ("seats", 19.8, 20.2), ("flew", 20.2, 20.5), ("empty", 20.5, 20.9), ("anyway", 20.9, 21.3)]
    now = [("seats", 10.6, 10.9), ("flew", 10.9, 11.1), ("empty", 11.1, 11.4), ("anyway", 11.4, 11.8)]
    assert _spoils(spec, y, 11.0, 10.0, 14.0, later, R)
    assert not _spoils(spec, y, 11.2, 10.0, 14.0, now, R)
    assert not _spoils(spec, {**y, "target": "nope"}, 11.0, 10.0, 14.0, later, R)


def test_each_money_pipe_part_lands_on_its_word(monkeypatch):
    """spine-comp's pipe audit (tools/pipe_parity.py): ep01 u046's exits landed 0.4 s before "worth less", every part
    timed to the state's word. Each part a shot changes gets a land targeted at its element id (what MoneyPipe.tsx's
    sync.targetFrame('land', part) reads): on its name, on the cut when named just before, else rippled from the
    state's land; a part the shot does not change, or holds back, gets none."""
    import studio.planner.plan as P
    assert P.pipe_changes({"state": "S3", "from_state": "S2"}) == ["exits", "box"]
    assert P.pipe_changes({"state": "S5", "from_state": "S4"}) == ["thread", "door"]
    assert P.pipe_changes({"state": "S8", "from_state": "S7"}) == ["outlet"]       # the flow turns back; leavers none
    assert P.pipe_changes({"state": "S5", "from_state": "S4", "hide": ["door"]}) == ["thread"]
    assert P.pipe_changes({"state": "S3"}) == []                                    # a build: setup on the cut
    monkeypatch.setattr(P, "build_captions", lambda inp: [{"words": [["tripwire", 8.6, 9.0], ["the", 10.2, 10.3],
                                                                      ["points", 10.3, 10.6], ["could", 11.0, 11.2],
                                                                      ["be", 11.2, 11.3], ["worth", 11.4, 11.7],
                                                                      ["less", 11.7, 12.0]]}])
    a = NS(component="money_pipe", start=10.0, end=14.0, props={"state": "S3", "from_state": "S2"},
           syncs=[{"event": "land", "target": None, "t": 10.3}])
    b = NS(component="money_pipe", start=10.0, end=14.0, props={"state": "S5", "from_state": "S4"}, syncs=[])
    assert P.name_pipe_lands(NS(), [a]) == 2
    got = {y["target"]: y["t"] for y in a.syncs if y.get("target")}
    assert abs(got["exits"] - 11.4) < 0.05             # on "worth less", not the state's word
    assert abs(got["box"] - 10.3) < 0.05               # named nowhere: with the state's land
    P.name_pipe_lands(NS(), [b])
    assert {y["target"]: y["t"] for y in b.syncs}["thread"] == 10.0   # "tripwire" said just before: on the cut


def _units(texts, para="P1"):
    from studio.planner.intent import figures_of
    out, t = [], 0.0
    for i, text in enumerate(texts):
        ws = [(x, t + 0.3 * k, t + 0.3 * k + 0.25) for k, x in enumerate(text.split())]
        figs = figures_of(ws, 0, len(ws), text)
        out.append(NS(id=f"u{i}", idx=i, para=para, text=text, start=t, end=t + 0.3 * len(ws),
                      intent=NS(figures=figs)))
        t += 0.3 * len(ws)
    return out


def test_two_figures_the_line_sets_against_each_other_are_one_comparison_card():
    """ep01 u025 > u026: miles from flying fell ninety seven percent while the program's net cash flow went up eighty.
    The same-figure carry rule leaves two different figure cards back to back; the planner makes them one comparison
    card over both lines (search 'merge', plan._shots_of), each side labelled by the narration's own subject and
    verb and landing on its own word. Not a pair: two subjects it cannot read, or two kinds of figure."""
    from studio.planner.moves import change_subject, pair_card
    us = _units(["In April and May, miles earned by flying United fell",
                 "about ninety seven percent. Over the same two months,",
                 "the program's net cash flow went up. By about eighty percent."])
    fa, fb = us[1].intent.figures[0], us[2].intent.figures[0]
    assert change_subject(us, us[1], fa) == ("miles earned by flying United", "fell")
    assert change_subject(us, us[2], fb) == ("the program's net cash flow", "went up")
    card = pair_card(us, us[1], fa, us[2], fb)
    assert card["left"] == {"label": "Miles earned by flying United", "value": 97.0, "suffix": "%", "decimals": 0,
                            "caption": "fell"}
    assert card["right"]["label"] == "The program's net cash flow" and card["right"]["caption"] == "went up"
    from studio.schemas.graphics import ComparisonProps
    ComparisonProps.model_validate(card)
    vs = _units(["It cost about ninety seven percent more.", "Then about eighty percent of them left."])
    assert pair_card(vs, vs[0], vs[0].intent.figures[0], vs[1], vs[1].intent.figures[0]) is None   # no subjects


def test_the_search_merges_a_pair_and_the_plan_draws_it_as_one_card():
    """search._joinable: the same figure carries, a readable pair merges, anything else is no join; _shots_of turns
    the merged pair into one comparison shot from the first line's start to the second's end."""
    from studio.planner.search import Planner
    us = _units(["In April and May, miles earned by flying United fell",
                 "about ninety seven percent. Over the same two months,",
                 "the program's net cash flow went up. By about eighty percent."])
    P = Planner.__new__(Planner)
    P.units = us
    fa, fb = us[1].intent.figures[0], us[2].intent.figures[0]
    card = lambda f: NS(component="hero_number", figure=f, move="hero_ink")  # noqa: E731
    assert P._joinable(card(fa), card(fb)) == "merge"
    assert P._joinable(card(fa), card(fa)) == "carry"
    ws = _units(["It cost about ninety seven percent more.", "Then about eighty percent of them left."])
    P2 = Planner.__new__(Planner)
    P2.units = ws
    assert P2._joinable(card(ws[0].intent.figures[0]), card(ws[1].intent.figures[0])) == ""


def test_a_fallback_line_that_opens_mid_sentence_takes_its_sentence():
    """ep02 u012's fallback card read 'one you probably hold, was written very differently.': the sentence's head is
    in the line before. The whole sentence, its aside dropped when it runs long."""
    from studio.planner.search import fallback_title
    t = fallback_title("one you probably hold, was written very differently.",
                       "With one paragraph in a contract. And the airline's other promise, the")
    assert t == "The airline's other promise was written very differently"
    assert fallback_title("one you probably hold.", "") == fallback_title("one you probably hold.")


def test_a_split_side_shows_its_figure_only_with_its_land(tmp_path):
    """A merged pair (ep01 u025: 'fell ... about ninety seven percent', then 'went up ... by about eighty percent')
    draws as one split card; the right side's '80%' showed on the cut, six seconds before the line said it."""
    import json
    import shutil
    import subprocess
    from pathlib import Path

    import pytest
    root = Path(__file__).resolve().parents[1]
    esb = root / "renderer/node_modules/.bin/esbuild"
    src = (root / "renderer/src/kit/worlds/compositions.tsx").read_text()
    body = src[src.index("export const SpotSplit"):src.index("const SPOT_SKIP")]
    assert "spotSplitShowAt(sync.frameOf('land', which))" in body and body.count("opacity: shown") == 2
    if not shutil.which("node") or not esb.exists():
        pytest.skip("needs node and the renderer's node_modules")
    entry = tmp_path / "entry.ts"
    entry.write_text(f"import * as M from {json.dumps(str(root / 'renderer/src/kit/worlds/compositions'))};\n"
                     "console.log(JSON.stringify([M.spotSplitShowAt(undefined), M.spotSplitShowAt(201), "
                     "M.spotSplitShowAt(3)]));\n")
    out = tmp_path / "e.cjs"
    subprocess.run([str(esb), str(entry), "--bundle", "--platform=node", "--format=cjs", "--log-level=error",
                    f"--outfile={out}"], check=True, cwd=root / "renderer")
    r = json.loads(subprocess.run(["node", str(out)], check=True, capture_output=True, text=True).stdout)
    assert r == [0, 195, 0]   # no land: on the cut; a land: 6 frames before the word, never before the cut
