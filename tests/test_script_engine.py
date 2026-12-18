"""The script engine's text helpers (markup, chunking, diagnostics) and craft loading. The v2 committee these
once served was removed (docs/audit/INTEGRITY_2026-12.md)."""
from __future__ import annotations

import pytest

from studio.script_engine import text as T
from studio.script_engine.craft import BUILTIN_RULES, load_craft

MARKED = """# ACT 1: The coupon
In June twenty twenty, United put a price on its frequent flyer program. [[open:L1]] Why would anyone believe it?
{{the 8-K, highlighted}} About twenty-two billion dollars. [[/hook]]

# ACT 2: The swipe
[[open:L2]] Every swipe of a card buys miles. The bank pays real money for them. [[close:L2]]
[[turn:T1]] That is not a coupon anymore. It is a currency.

The lenders said yes. [[close:L1]] The end."""


def test_spoken_strips_markup_and_keeps_paragraphs():
    sp = T.spoken(MARKED)
    assert "[[" not in sp and "{{" not in sp and "ACT" not in sp
    assert sp.count("\n\n") == 2
    assert sp.startswith("In June twenty twenty, United")
    assert "Why would anyone believe it? About twenty-two" in sp


def test_tags_have_times():
    tg = T.tags(MARKED, wpm=60)  # one word a second
    kinds = [(t.kind, t.id) for t in tg]
    assert kinds[0] == ("open", "L1") and ("/hook", None) in kinds
    hook = next(t for t in tg if t.kind == "/hook")
    assert hook.word == len(T.spoken(MARKED.split("[[/hook]]")[0]).split())


def test_chunks_roundtrip_and_cover_every_word():
    long = "\n\n".join(" ".join(f"w{i}x{j}." for j in range(30)) for i in range(6))
    ch = T.chunk(long, wpm=150, seconds=20)
    assert len(ch) >= 3
    assert T.spoken(T.join_chunks(ch)).split() == T.spoken(long).split()
    assert ch[0].start == 0 and all(a.end == pytest.approx(b.start) for a, b in zip(ch, ch[1:]))


def test_chunk_keeps_headings_with_their_paragraph():
    ch = T.chunk(MARKED, wpm=155, seconds=10)
    assert all(not c.marked.strip().endswith("ACT 2: The swipe") for c in ch)
    assert T.spoken(T.join_chunks(ch)) == T.spoken(MARKED)


def test_diagnose_finds_digits_banned_loops_and_gaps():
    bad = ("It cost $5 billion in 2020. Let that sink in. [[open:L1]] [[open:L2]] [[open:L3]] [[open:L4]] "
           + "word " * 200 + "[[close:L3]] [[close:L2]] [[close:L4]] Done.")
    d = T.diagnose(bad, wpm=155, banned=["let that sink in"])
    text = "\n".join(d.problems)
    assert "digits" in text and "symbols" in text and "let that sink in" in text
    assert "loops open at once" in text
    assert "L3 closes before L2" in text
    assert "L1 never closes" in text
    assert "no [[/hook]] marker" in text
    assert "no turn, open or close between" in text


def test_diagnose_clean_script_and_central_loop_closes_last():
    d = T.diagnose(MARKED, wpm=155, banned=["let that sink in"])
    assert not any("closes before" in p or "never closes" in p or "digits" in p for p in d.problems)
    assert d.hook_ends is not None


def test_number_density():
    s = "It was twenty-two billion, then eleven billion, then forty million a day. " + "calm words here. " * 40
    d = T.diagnose(s + "[[/hook]]", wpm=155, banned=[])
    assert any("three figures" in p for p in d.problems)


def test_house_craft_yaml_feeds_lint_rubric_and_prompts():
    from studio.script_engine.craft import HOUSE_CRAFT
    if not HOUSE_CRAFT.exists():
        pytest.skip("no studio/craft/house_craft.yaml")
    c = load_craft()
    assert c.source == "house_craft.yaml" and c.path is not None
    block = c.prompt_block()
    # nothing is truncated: the monetisation and audio sections and the banned patterns reach the writer
    assert "numbered_answers" in block and "MONETIZATION GUARDRAILS" in block and "AUDIO" in block
    assert "contrastive_negation" in block and "(?i)" not in block  # pattern ids and reasons, not regexes
    assert c.rubric and c.exit_codes and len(c.personas) >= 4
    lt = c.lint("It wasn't a coupon. It was a currency. It wasn't a loan. It was a cage. Let that sink in.")
    assert any("contrastive_negation" in h for h in lt["hard"]) and any("let that sink in" in h for h in lt["hard"])
    d = T.diagnose("It wasn't a coupon. It was a currency. It wasn't a loan. It was a cage. [[/hook]]",
                   wpm=c.wpm, banned=c.banned, extra=c.lint("It wasn't a coupon. It was a currency. It wasn't a loan. "
                                                            "It was a cage.")["problems"])
    assert any(p.startswith("house lint: contrastive_negation") for p in d.problems)


def test_craft_falls_back_and_reads_any_yaml_shape(tmp_path):
    c = load_craft(tmp_path / "missing.yaml")
    assert c.source == "built-in" and c.rules == BUILTIN_RULES and "NON-NEGOTIABLES" in c.prompt_block()
    y = tmp_path / "house_craft.yaml"
    y.write_text("hooks:\n  rules:\n    - Confirm the click in 5 seconds\npacing:\n  narration_wpm: 162\n"
                 "language:\n  banned_phrases: [smash that like, In this essay]\n"
                 "panel:\n  personas:\n    - name: Ana\n      who: a nurse on night shift\n")
    c = load_craft(y)
    assert c.source == "house_craft.yaml" and c.wpm == 162
    assert "smash that like" in c.banned and "in this essay" in c.banned
    assert "Confirm the click in 5 seconds" in c.rules and BUILTIN_RULES in c.rules
    assert c.personas and "nurse" in c.personas[0]
