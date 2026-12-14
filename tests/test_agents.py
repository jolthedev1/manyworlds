import pytest

from studio.agents import creative
from studio.agents.director import direct, pick_shot_list
from studio.llm import FakeLLM, strict_schema
from studio.schemas.channel import ChannelBible
from studio.schemas.creative import Claim, Dossier, ScriptDraft, Source

from .conftest import make_alignment, make_shotlist
from pathlib import Path

BIBLE = ChannelBible.model_validate_json((Path(__file__).resolve().parent.parent / "fixtures" / "channel_business.json").read_text())


def draft(did, claims=("c1",)):
    return ScriptDraft(idea_id="i", draft_id=did, title="T", sections=[
        {"id": "s1", "title": "Open", "lines": [{"text": "United borrowed 6.8 billion dollars.", "claim_ids": list(claims)}]}])


def verdict(pref, crit="x", conf=1.0):
    return {"judge": "j", "criterion": crit, "candidate_a": "a", "candidate_b": "b", "preferred": pref, "confidence": conf}


def test_strict_schema_closes_objects():
    s = strict_schema(ScriptDraft)
    def walk(n):
        if isinstance(n, dict):
            if n.get("type") == "object":
                assert n.get("additionalProperties") is False
            for v in n.values():
                walk(v)
        elif isinstance(n, list):
            for v in n:
                walk(v)
    walk(s)


def test_pick_best_round_robin():
    drafts = [draft("A"), draft("B"), draft("C")]
    n_crit = len(creative.SCRIPT_CRITERIA)
    # B beats everyone on every criterion; A beats C
    answers = []
    for a, b in [("A", "B"), ("A", "C"), ("B", "C")]:
        win = "b" if b == "B" else ("a" if a == "B" or a == "A" else "b")
        answers += [verdict(win)] * n_crit
    seq = list(answers)

    class Seq(FakeLLM):
        def structured(self, **kw):
            self.calls.append(kw)
            return kw["schema"].model_validate(seq.pop(0))

    best, wins = creative.pick_best(Seq({}), drafts, "reference", video_id="v")
    assert best.draft_id == "B"
    assert not seq


def test_verify_quotes_drops_claims_not_on_page():
    d = Dossier(idea_id="i", summary="s", sources=[Source(id="s1", url="u1", title="t"), Source(id="s2", url="u2", title="t")],
                claims=[Claim(id="c1", text="x", source_ids=["s1"], supporting_quote="United Airlines   borrowed $6.8 billion"),
                        Claim(id="c2", text="y", source_ids=["s1"], supporting_quote="something invented by the model"),
                        Claim(id="c3", text="z", source_ids=["s2"], supporting_quote="page could not be fetched")])

    def fetch(url):
        if url == "u2":
            raise OSError("403")
        return "<p>In June, United Airlines borrowed $6.8 billion against MileagePlus.</p>"

    checked, log = creative.verify_quotes(d, fetch=fetch)
    assert [c.id for c in checked.claims] == ["c1"]
    assert len(log) == 3


def test_fact_check_backstop_catches_unknown_claim_ids():
    d = Dossier(idea_id="i", summary="s", sources=[], claims=[])
    llm = FakeLLM({"fact_checker": [{"draft_id": "A", "passed": True, "verdicts": []}]})
    rep = creative.fact_check(llm, draft("A", claims=("c9",)), d, video_id="v")
    assert not rep.passed and rep.verdicts[-1].verdict == "needs_source"


def test_direct_voice_cannot_change_the_words():
    d = draft("A")
    notes = {"sections": [{"id": d.sections[0].id, "delivery": "wry"}],
             "lines": [{"line": 0, "direction": "flat", "pause_after": 0.8, "emphasis": ["billion", "not-in-line"]},
                       {"line": 99, "direction": "ignored"}]}
    llm = FakeLLM({"voice_director": [notes]})
    ds = creative.direct_voice(llm, d, BIBLE, video_id="v")
    assert ds.plain_text().split() == d.text().split()          # built from the draft, not copied back
    first = ds.all_lines()[0]
    assert first.direction == "flat" and first.pause_after == 0.8
    assert first.emphasis == ["billion"]                       # stress only words the line has
    assert ds.sections[0].delivery == "wry" and ds.voice_id == BIBLE.voice_id
    assert "0: " in llm.calls[0]["prompt"]                      # the director sees numbered lines


def test_director_resolves_timing_and_judge_picks():
    al = make_alignment()
    a, b = make_shotlist(), make_shotlist(types=("stock", "motion_graphic", "ai_still"))
    llm = FakeLLM({"director": [{"rationale": "r", "shot_list": a.model_dump(by_alias=True)}],
                   "judge.shot_list": [verdict("b")]})
    sl = direct(llm, al, BIBLE, video_id="v1", title="T", variant="x")
    assert sl.beats[0].end is not None
    assert pick_shot_list(llm, sl, b.resolve_timing(al), video_id="v1").beats[0].shot.type.value == "stock"


def test_free_form_dicts_round_trip_through_strict_schema():
    import json
    from studio.agents.director import ShotListCandidate
    from studio.llm import decode_free_dicts
    s = json.dumps(strict_schema(ShotListCandidate))
    assert "JSON object, encoded as a string" in s and '"const"' not in s
    sl = make_shotlist().model_dump(by_alias=True)
    for b in sl["beats"]:
        if b["shot"]["graphic"]:
            b["shot"]["graphic"]["props"] = json.dumps(b["shot"]["graphic"]["props"])
    out = ShotListCandidate.model_validate(decode_free_dicts({"rationale": "r", "shot_list": sl}, ShotListCandidate))
    assert out.shot_list.beats[1].shot.graphic.props["value"] == 6.8
