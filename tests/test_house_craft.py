"""House craft YAML: loads, stays compatible with the script engine, and its checks catch the tics they name."""

from studio import craft

BAD = ("In this video, we look at a coupon. Then the banks showed up. Then the planes stopped. "
       "It wasn't a coupon. It was a currency. That's not a loan. That's a lifeline. "
       "Not a plane. Not a ticket. A promise. Why? Why? Enter: Chase.")

GOOD = ("June twelfth, twenty twenty. Scott Kirby has been running United Airlines for twenty-three days, and most "
        "of its planes are parked while it burns through about forty million dollars of cash a day. Three banks have "
        "agreed to lend it five billion dollars. Against the one thing United owns that kept bringing in cash while "
        "the planes sat still. United put a number on it three days later: about twenty-two billion dollars. On the "
        "day the banks signed, the stock market valued every share of United, combined, at about eleven and a half "
        "billion. United's price for that one piece was nearly twice the airline's stock. It was the frequent "
        "flyer program. And if you had an account, your name was in the deal.")


def test_loads_with_required_sections_and_valid_rules():
    c = craft.load()
    assert c["narration_wpm"] == 155
    assert "open_loops_max" not in c["reveal_cadence"] and c["reveal_cadence"]["active_loops_max"] == 4
    assert len(c["personas"]) >= 4 and all("who" in p for p in c["personas"])
    assert len(c["packaging"]["title_formulas"]) >= 6
    weights = [d["weight"] for d in c["critic_rubric"]["dimensions"]]
    assert abs(sum(weights) - 1.0) < 1e-6
    assert all(p["_re"].pattern for p in c["banned_patterns"])


def test_lint_flags_cookie_cutter_script():
    r = craft.lint(BAD)
    assert "in this video" in r["banned_phrases"]
    for pid in ("contrastive_negation", "then_chain", "enter_x", "bare_why"):
        assert pid in r["patterns"], pid
    assert any("questions in a row" in p for p in r["problems"])


def test_lint_passes_scene_first_hook():
    r = craft.lint(GOOD)
    assert not r["banned_phrases"] and not r["patterns"], r


def test_rubric_total_and_pass_rule():
    dims = [d["id"] for d in craft.load()["critic_rubric"]["dimensions"]]
    good = craft.rubric_total({d: 8 for d in dims})
    assert good["passed"] and good["total"] == 8
    weak = craft.rubric_total({**{d: 9 for d in dims}, "people_stakes": 4})
    assert not weak["passed"] and weak["weakest"] == "people_stakes"


def test_script_engine_reads_house_values():
    from studio.script_engine.craft import load_craft
    c = load_craft(craft.PATH)
    assert c.source == "house_craft.yaml" and c.wpm == 155
    assert "in this video" in c.banned and "we'll get there" in c.banned
    assert c.personas and "nurse" in c.personas[0]
