"""The flywheel (studio/flywheel): harvesting judge verdicts into gold pairs, the mined craft rules, their measured
agreement, the held-out ranker, notes_for, and the offline prompt-triage harness. All $0, no model calls."""
from __future__ import annotations

import json
import re
import subprocess
from pathlib import Path

import pytest

from studio.flywheel import data as D
from studio.flywheel import experiment as E
from studio.flywheel import harvest as H
from studio.flywheel import mine as M
from studio.flywheel import notes_for
from studio.flywheel import ranker as R
from studio.flywheel import rules as RU

pytestmark = pytest.mark.evals

ROOT = Path(__file__).resolve().parents[1]


def _fires(rule_id: str, text: str) -> int:
    return len(RU.BY_ID[rule_id].hits(RU.Doc(text)))


# ------------------------------------------------------------------------------------ rules

def test_signpost_and_meta_and_label():
    assert _fires("signpost", "Hold on to that number. It comes back at the very end.") == 2
    assert _fires("signpost", "Here's the thing: nobody checked.") == 1
    assert _fires("signpost", "He held the card in his hand. He flew to London.") == 0
    assert _fires("meta_telling", "The famous version of this story is simple.") == 1
    assert _fires("meta_telling", "He walked to the counter.") == 0
    assert _fires("label_lecture", "Insurers have a name for this: adverse selection.") == 1


def test_abstract_open_is_a_thesis_before_a_scene():
    essay = ("In nineteen eighty one, American Airlines made two promises that could not have been more different. "
             "One became a loyalty business.")
    scene = "Steve Rothstein walked up to the counter at O'Hare. He didn't have a ticket."
    vague = "Some things matter more than others. Ideas have a way of spreading."
    assert _fires("abstract_open", essay) == 1
    assert _fires("abstract_open", "This is the story of how a bank lost its nerve. " + scene) == 1
    assert _fires("abstract_open", vague) == 1
    assert _fires("abstract_open", scene) == 0


def test_repetition_rules():
    s = "The prime rate, in nineteen ninety-three, averaged six percent."
    assert _fires("repeated_sentence", f"{s} Then it fell. {s}") == 1
    p1 = "The airline sold the pass as a loan from its customers with no interest and no end date at all, ever."
    p2 = "So the pass was a loan from customers: no interest, no end date at all, the airline sold it as a loan."
    assert _fires("restated_paragraph", f"{p1}\n\n{p2}") == 1
    assert _fires("restated_paragraph", f"{p1}\n\nRothstein flew to London for lunch on a Tuesday in March.") == 0


def test_ending_rules():
    q = "He flew for years.\n\nSo what, exactly, did the lenders get?"
    assert _fires("question_ending", q) == 1
    assert _fires("question_ending", "He flew for years.\n\nThat one doesn't need a letter.") == 0
    assert _fires("summary_ending", "He flew.\n\nIn the end, the lesson is that promises cost money.") == 1
    assert _fires("ending_on_viewer", "He flew.\n\nYour miles sit behind that debt now.") == 1
    rk = RU.BY_ID["ending_on_viewer"]
    assert rk.bonus and rk.score(RU.Doc("He flew.\n\nYour miles.")) < rk.score(RU.Doc("He flew.\n\nThe bank won."))


def test_structure_rules():
    dl = "\n\n".join(f"Nineteen eighty-{w}. Something happened." for w in ("one", "two", "three"))
    assert _fires("dateline_openers", dl) == 3
    assert _fires("dateline_openers", "Nineteen eighty-one. Something happened.") == 0
    assert _fires("and_then", "And then he flew. And then he sued.") == 2
    assert _fires("and_then", "And then he flew.") == 0
    role = "The customer flew. The customer booked. The customer sued."
    assert _fires("role_for_name", role) == 3
    assert _fires("role_for_name", "The man flew. The passenger slept. The banker called.") == 0
    assert _fires("vague_placeholders", "He made a lot of bookings in a big city.") == 1
    assert _fires("docket_procedure", "The court denied both motions on the counterclaims, without prejudice.") == 1
    assert _fires("hype", "Buckle up: this is shocking.") == 1
    assert _fires("question_stack", "Why? How?") == 1
    assert _fires("answered_at_once", "Why would a bank lend? Because the miles were worth more.") == 1


def test_rate_rules_normalise_for_length():
    r = RU.BY_ID["signpost"]
    short = "Hold on to that number. He flew."
    long = short + " He flew again." * 50
    assert r.score(RU.Doc(short)) > r.score(RU.Doc(long)) > 0


def test_every_rule_has_a_note_and_mining_themes():
    for r in RU.RULES:
        assert r.themes and r.title and (r.note or r.bonus), r.id
        assert r.kind in ("rate", "flag", "count")


# ------------------------------------------------------------------------------------ mining and agreement

def _item(i, good, bad, group="g"):
    return D.Item(f"i{i}", good, bad, group, "judged")


def test_rule_agreement_votes_and_abstains():
    items = [_item(0, "He flew.", "Hold on to that. He flew."),         # right
             _item(1, "Park that thought. He flew.", "He flew."),       # wrong
             _item(2, "He flew.", "He sued.")]                          # abstains
    st = M.rule_agreement(RU.BY_ID["signpost"], items)
    assert (st.votes, st.right, st.abstain) == (2, 1, 1)
    assert not st.keep()


def test_wilson_interval():
    lo, hi = D.wilson(21, 30)
    assert 0.5 < lo < 0.7 < hi < 0.85
    assert D.wilson(0, 0) == (0.0, 1.0)


def test_exit_lift_finds_quoted_exit_lines():
    text = "He walked in. Hold on to that number, it comes back. He flew to London. He sued in Texas."
    h = H.sha(text)
    p = H.Pair(id="x", source="t", group="g", a=h, b="zz", a_label="", b_label="",
               reads=[H.Read("gpt", "ab", "b", exit_a="'Hold on to that number, it comes back' stalls.")])
    k, n, lift = M.exit_lift(RU.BY_ID["signpost"], [p], {h: text})
    assert (k, n) == (1, 1) and lift > 1


def test_themes_count_complaints_about_the_loser():
    p = H.Pair(id="x", source="t", group="g", a="a", b="b", a_label="", b_label="",
               reads=[H.Read("gpt", "ab", "b", why="A over-signposts constantly.", exit_a="")])
    assert M.themes([p])["signpost"] == 1


# ------------------------------------------------------------------------------------ the ranker

def _synthetic():
    """A rule that predicts in every group (signpost) and one that only 'works' inside group g0 (hype)."""
    items = []
    for g in range(4):
        for k in range(4):
            items.append(_item(f"{g}{k}", f"He flew {k} times.", f"Hold on to that. He flew {k} times.", f"g{g}"))
    for k in range(4):
        items.append(_item(f"h{k}", f"Buckle up. He sued {k}.", f"He sued {k}.", "g0"))   # hype rewarded, once
    return items


def test_fit_keeps_predictive_rules_only():
    rk = R.fit(_synthetic())
    assert "signpost" in rk.weights and rk.weights["signpost"] > 0
    assert "hype" not in rk.weights                    # 0 of 4 agree on the pooled set


def test_held_out_never_trains_on_its_own_group():
    items = _synthetic()
    held = R.logo(items)
    assert set(v["group"] for v in held.values()) == {"g0", "g1", "g2", "g3"}
    # the anti-hype pairs live in g0 only: with g0 held out, hype is never selected
    assert all("hype" not in v["kept"] for v in held.values() if v["group"] == "g0")
    acc, n = R.accuracy(R.fit(items), items)
    assert n == len(items) and acc >= 16


def test_frozen_model_loads_and_scores():
    rk = R.load()
    assert rk.weights and set(rk.weights) <= set(RU.BY_ID)
    assert rk.prefer("He flew to London.", "Hold on to that number. Park the second one. He flew to London.") == "a"


def test_committed_numbers_beat_the_old_checks_held_out():
    """The headline: on the judged pairs the held-out ranker beats the old checks and the length-only baseline."""
    J, B = D.judged(), D.built()
    if not J:
        pytest.skip("no harvested gold")
    rep = R.report(J, B)
    assert rep["judged"]["n"] >= 25
    assert rep["judged"]["test"] > R.checks_baseline(J)["ties_half"]
    assert rep["judged"]["test"] > sum(len(i.good.split()) < len(i.bad.split()) for i in J) / len(J)
    assert rep["built"]["test_strict"] > 0.5926   # the old instrument's seen_share on the built pairs


# ------------------------------------------------------------------------------------ notes_for

def test_notes_for_quotes_the_offending_lines():
    text = ("This is the story of how a promise broke. Hold on to that number, because it comes back at the very end.\n\n"
            "The customer flew. The customer booked. The customer sued.\n\nSo what did the lenders get?")
    notes = notes_for(text)
    assert notes and all(n.startswith("FLYWHEEL (") for n in notes)
    joined = " ".join(notes)
    assert "Hold on to that number" in joined and "signpost" in joined
    assert len(notes_for(text, limit=2)) == 2


def test_notes_for_a_clean_landing_script_is_short():
    text = "Steve Rothstein walked up to the counter at O'Hare. He had no ticket.\n\nYour miles are in that letter too."
    assert len(notes_for(text)) <= 1


# ------------------------------------------------------------------------------------ the harvester

def _git_repo(tmp: Path) -> None:
    subprocess.run(["git", "init", "-q"], cwd=tmp, check=True)


def test_lab_runs_and_dedupe(tmp_path):
    lab = tmp_path / "examples/ep09/script_lab/ab_runs"
    (tmp_path / "examples/ep09/script_lab/drafts").mkdir(parents=True)
    lab.mkdir(parents=True)
    new, old = "He flew to London for lunch. " * 3, "Here's the thing: airlines sell miles. " * 3
    (tmp_path / "examples/ep09/script_lab/drafts/d1.txt").write_text(new)
    (tmp_path / "examples/ep09/script_lab/drafts/generic.txt").write_text(old)
    v = {"judge": "vendor/gpt-test-9", "order": "new first", "overall": "new", "criteria": {"hook_30s": "new"},
         "reasoning": "A opens on a scene.", "click_away_old": "\"Here's the thing: airlines sell miles\" stalls."}
    run = {"new": "examples/ep09/script_lab/drafts/d1.txt", "old": "examples/ep09/script_lab/drafts/generic.txt",
           "new_words": len(new.split()), "old_words": len(old.split()), "verdicts": [v, dict(v, order="old first")]}
    (lab / "d1_vs_generic.json").write_text(json.dumps(run))
    (lab / "d1_vs_generic_retry.json").write_text(json.dumps(run))      # the same reads again: counted once
    h = H.Harvest(tmp_path)
    h.lab_runs()
    pairs = h.pairs = H.dedupe(h.pairs)
    assert len(pairs) == 1
    p = pairs[0]
    assert p.winner == "a" and p.votes() == {"a": 2, "b": 0, "tie": 0} and p.agreement == 1.0
    assert p.criterion_winners() == {"hook_30s": "a"}
    assert {r.judge for r in p.reads} == {"gpt"}                         # family only, never the model ID
    summ = h.write(tmp_path / "gold")
    assert summ["pairs"] == 1 and len(list((tmp_path / "gold/texts").glob("*.txt"))) == 2
    back, texts = H.load(tmp_path / "gold")
    assert back[0].winner == "a" and texts[back[0].a].startswith("He flew")


def test_lab_run_with_wrong_word_count_is_skipped(tmp_path):
    d = tmp_path / "examples/ep09/script_lab"
    (d / "ab_runs").mkdir(parents=True)
    (d / "a.txt").write_text("one two three")
    (d / "b.txt").write_text("four five six")
    (d / "ab_runs/x.json").write_text(json.dumps({"new": "examples/ep09/script_lab/a.txt", "old": "examples/ep09/script_lab/b.txt",
                                                  "new_words": 900, "verdicts": [{"judge": "x/y", "overall": "new"}]}))
    h = H.Harvest(tmp_path)
    h.lab_runs()
    assert h.pairs == [] and "not the text it judged" in h.skipped[0]


def test_untracked_texts_are_never_written(tmp_path):
    _git_repo(tmp_path)
    (tmp_path / "x.txt").write_text("text")
    h = H.Harvest(tmp_path)
    assert h.add_text("text", tmp_path / "x.txt") is None                # inside git, not tracked


def test_dedupe_merges_swapped_sides():
    r = H.Read("gpt", "ab", "a", {"hook": "a"}, "A wins", "", "")
    p = H.Pair(id="1", source="s", group="g", a="X", b="Y", a_label="", b_label="", reads=[r])
    q = H.Pair(id="2", source="s", group="g", a="Y", b="X", a_label="", b_label="",
               reads=[H.Read("gemini", "ab", "b", {"hook": "b"}, "B wins", "", "")])
    (m,) = H.dedupe([p, q])
    assert m.votes() == {"a": 2, "b": 0, "tie": 0} and m.criteria()["hook"]["a"] == 2


def test_family_hides_model_ids():
    assert H.family("vendor/gpt-test-1") == "gpt" and H.family("vendor/gemini-test-2") == "gemini"
    assert "/" not in H.family("someone/new-model-9")


# ------------------------------------------------------------------------------------ the committed gold

def _tracked() -> set[str]:
    try:
        out = subprocess.run(["git", "ls-files", "-z"], cwd=ROOT, capture_output=True, check=True).stdout
    except (OSError, subprocess.CalledProcessError):
        pytest.skip("not a git checkout")
    return {p for p in out.decode().split("\0") if p}


def test_committed_gold_is_consistent_and_clean():
    pairs, texts = H.load()
    if not pairs:
        pytest.skip("no harvested gold")
    tracked = _tracked()
    model_id = re.compile(r"\b(?:openai|google|anthropic|moonshotai|qwen|x-ai|deepseek|meta-llama)/[\w.-]+")
    raw = (H.GOLD_DIR / "pairs.jsonl").read_text()
    assert not model_id.search(raw)
    ids = set()
    for p in pairs:
        assert p.id not in ids
        ids.add(p.id)
        assert p.a in texts and p.b in texts and p.a != p.b
        assert H.sha(texts[p.a]) == p.a and H.sha(texts[p.b]) == p.b
        for ref in (p.a_ref, p.b_ref):
            assert ref in tracked or not tracked, ref                   # only text the repo already commits
        assert p.reads and all(r.overall in ("a", "b", "tie") for r in p.reads)
    keys = [tuple(sorted((p.a, p.b))) for p in pairs]
    assert len(keys) == len(set(keys))                                   # de-duplicated
    assert all(H.sha(t) in {x for p in pairs for x in (p.a, p.b)} for t in texts.values())


def test_committed_texts_match_their_sources():
    pairs, texts = H.load()
    if not pairs:
        pytest.skip("no harvested gold")
    for p in pairs:
        for h, ref in ((p.a, p.a_ref), (p.b, p.b_ref)):
            src = ROOT / ref
            if not src.exists():
                continue
            if src.suffix == ".txt":
                assert texts[h] == src.read_text().strip()
            elif src.suffix == ".jsonl":
                assert any(texts[h] in (g["good"].strip(), g["bad"].strip())
                           for g in map(json.loads, filter(str.strip, src.read_text().splitlines())))
            elif src.name == "directed_script.json":
                assert texts[h] == H.gate_text(src).strip()


# ------------------------------------------------------------------------------------ the triage harness

def test_triage_verdicts():
    base = "Steve Rothstein walked to the counter. He had no ticket.\n\nHe flew to London."
    better = base + "\n\nYour miles are in that letter too."
    worse = "This is the story of a promise. Hold on to that number.\n\n" + base + "\n\nSo what did they get?"
    rows = {r.name: r for r in E.triage({"better": better, "worse": worse}, base)}
    assert rows["better"].verdict == "promising" and rows["better"].margin > 0
    assert rows["worse"].verdict == "worse" and "signpost" in rows["worse"].worse_rules
    assert "promising" in E.triage_md(list(rows.values()))


def test_read_candidate_formats(tmp_path):
    (tmp_path / "final.txt").write_text("  He flew.  \n")
    assert E.read_candidate(tmp_path / "final.txt") == "He flew."
    assert E.read_candidate(tmp_path) == "He flew."
    with pytest.raises(FileNotFoundError):
        E.read_candidate(tmp_path / "missing.txt")
    champ = ROOT / "fixtures/evals/script/champion_ep02/directed_script.json"
    if champ.exists():
        assert len(E.read_candidate(champ).split()) > 500


def test_replay_ignores_the_prompt(tmp_path):
    cas = tmp_path / "cassette"
    cas.mkdir()
    (cas / "revise.p1.json").write_text(json.dumps({"agent": "revise.p1", "model": "m", "response": {"x": 1}}))
    out = E.replay_is_prompt_blind(tmp_path, "revise.p1")
    assert out == {"checked": True, "agent": "revise.p1", "prompt_blind": True}
    assert E.stage_inputs(tmp_path, "revise")["cassette_agents"] == ["revise.p1"]


def test_shape_rules_measured_and_three_in_the_ranker():
    """The story-shape rules (studio.story.shape) are all measurable; only the three that raised held-out agreement
    on both gold sets sit in RULES (docs/STORY_ENGINE.md, "Story shape")."""
    assert {r.id for r in RU.SHAPE_RULES} <= set(RU.BY_ID)
    assert sorted(r.id for r in RU.RULES if r.id.startswith("shape_")) == sorted(RU.IN_RANKER)
    d = RU.Doc("Friday. " * 5 + "\n\nOn Friday the man left. Friday again.")
    rep = RU.BY_ID["shape_repetition"]
    assert rep.kind == "count" and rep.score(d) >= 1
