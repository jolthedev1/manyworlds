"""studio.spend: no paid call leaves the process without an approved amount (the owner's rule: no spend without
explicit approval, whatever a default budget says)."""
from __future__ import annotations

import urllib.request

import pytest

from studio import spend
from studio.llm import LLMBudgetExceeded, SpendRefused


@pytest.fixture(autouse=True)
def _clean(monkeypatch):
    monkeypatch.delenv(spend.ENV, raising=False)
    spend.reset_for_tests()
    yield
    spend.reset_for_tests()


@pytest.fixture
def no_network(monkeypatch):
    sent = []

    def urlopen(req, *a, **k):
        sent.append(getattr(req, "full_url", req))
        raise AssertionError(f"a request was sent: {sent[-1]}")
    monkeypatch.setattr(urllib.request, "urlopen", urlopen)
    return sent


def test_nothing_is_approved_by_default():
    assert spend.approved_usd() == 0.0
    with pytest.raises(spend.SpendNotApproved, match="no spend is approved"):
        spend.authorize("openrouter")


def test_an_approval_covers_spend_up_to_its_amount(monkeypatch):
    monkeypatch.setenv(spend.ENV, "1.00")
    spend.authorize("openrouter", 0.4)
    spend.record(0.7)
    spend.authorize("openrouter", 0.2)
    with pytest.raises(spend.SpendNotApproved, match="used up"):
        spend.authorize("openrouter", 0.4)


def test_garbage_or_negative_approval_approves_nothing(monkeypatch):
    for v in ("", "abc", "-3", "0"):
        monkeypatch.setenv(spend.ENV, v)
        assert spend.approved_usd() == 0.0


def test_a_refusal_is_a_budget_stop_so_every_free_fallback_applies():
    with pytest.raises(LLMBudgetExceeded):
        spend.authorize("x")
    assert issubclass(SpendRefused, spend.SpendNotApproved)


def test_openrouter_text_sends_nothing_unapproved(no_network):
    from studio.llm import OpenRouterLLM
    with pytest.raises(SpendRefused):
        OpenRouterLLM()._post({"model": "m", "messages": []})
    assert no_network == []


def test_openrouter_images_send_nothing_unapproved(no_network):
    from studio.providers import openrouter_image as OI
    with pytest.raises(SpendRefused):
        OI._post({"model": "m"})
    assert no_network == []


def test_fal_submissions_are_guarded_but_status_polls_are_not(no_network):
    from studio.providers import hosted
    with pytest.raises(SpendRefused):
        hosted._http("POST", "https://queue.fal.run/some/model", {}, {"prompt": "x"})
    assert no_network == []
    with pytest.raises(AssertionError):   # a GET goes through to the (patched) network: polling is free
        hosted._http("GET", "https://queue.fal.run/status", {})


def test_runpod_jobs_are_guarded(no_network):
    from studio.providers.comfyui import RunPodComfy
    from studio.score.generate import AceStepRunPod
    with pytest.raises(SpendRefused):
        RunPodComfy("ep")._req("https://api.runpod.ai/v2/ep/runsync", {"input": {}})
    with pytest.raises(SpendRefused):
        AceStepRunPod("ep")._http("run", {"input": {}})
    assert no_network == []


def test_injected_transports_never_reach_the_guard():
    """Tests and replays inject transports: they run with nothing approved."""
    from studio.llm import OpenRouterLLM
    llm = OpenRouterLLM(transport=lambda body: {"choices": [{"message": {"content": "{}"}}], "usage": {"cost": 0}})
    assert llm.transport({"model": "m"})["usage"]["cost"] == 0


def test_studio_run_approve_spend_sets_the_approval_for_that_process(monkeypatch, tmp_path):
    import os

    from studio.run import cli
    monkeypatch.setattr(cli, "parse", lambda argv: cli.argparse.Namespace(
        target=str(tmp_path / "none"), approve_spend=1.5, status=True, overrides=None, run_id=None))
    cli.main([])
    assert os.environ[spend.ENV] == "1.5"
    monkeypatch.delenv(spend.ENV)


def test_fish_voice_is_guarded_for_the_real_sdk_client(tmp_path, monkeypatch):
    pytest.importorskip("fishaudio")
    from studio.providers.hosted import FishTTS
    calls = []
    Real = type("FishAudio", (), {"__module__": "fishaudio.client",
                                  "tts": property(lambda self: calls.append(1) or None)})
    tts = FishTTS(client=Real(), usd_per_million_bytes=15)
    monkeypatch.setenv("FISH_VOICE_ID", "v")
    with pytest.raises(SpendRefused):
        tts.synthesize("Hello there.", tmp_path / "a.wav", voice_id=None)
    assert calls == []   # refused before the client was touched
