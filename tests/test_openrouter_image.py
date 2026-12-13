import base64, io
import pytest
from PIL import Image

from studio.providers import image_provider
from studio.providers.base import ProviderNotConfigured
from studio.providers.openrouter_image import Budget, BudgetExceeded, OpenRouterImageProvider, aspect


def _png():
    b = io.BytesIO(); Image.new("RGB", (8, 8), "red").save(b, "PNG"); return base64.b64encode(b.getvalue()).decode()


@pytest.fixture(autouse=True)
def _reset(monkeypatch):
    Budget.spent = 0.0
    yield
    Budget.spent = 0.0


def test_aspect():
    assert aspect(1280, 720) == "16:9" and aspect(1000, 1000) == "1:1"


def test_not_on_allowlist():
    with pytest.raises(ProviderNotConfigured):
        OpenRouterImageProvider("google/gemini-3.1-flash-image-preview")


def test_factory(monkeypatch):
    monkeypatch.setenv("STUDIO_IMAGE", "openrouter:bytedance-seed/seedream-5-5")
    assert isinstance(image_provider(), OpenRouterImageProvider)


def test_budget_default_zero_refuses(tmp_path, monkeypatch):
    monkeypatch.delenv("STUDIO_IMAGE_BUDGET_USD", raising=False)
    calls = []
    p = OpenRouterImageProvider("bytedance-seed/seedream-5-5", transport=lambda b: calls.append(b))
    with pytest.raises(BudgetExceeded):
        p.generate("x", tmp_path / "a", width=1280, height=720, seed=1)
    assert not calls


def test_generate_writes_png_and_charges(tmp_path, monkeypatch):
    monkeypatch.setenv("STUDIO_IMAGE_BUDGET_USD", "0.05")
    sent = []
    def t(body):
        sent.append(body); return {"data": [{"b64_json": _png()}], "usage": {"cost": 0.021}}
    p = OpenRouterImageProvider("bytedance-seed/seedream-5-5", transport=t)
    r = p.generate("a red cube", tmp_path / "a", width=1280, height=720, seed=7, transparent=True)
    assert r.path.exists() and r.cost_usd == 0.021 and Budget.spent == pytest.approx(0.021)
    assert sent[0]["background"] == "transparent" and sent[0]["aspect_ratio"] == "16:9"
    assert r.generation.provider == "openrouter" and r.generation.seed == 7
    # second call would exceed the cap: 0.021 + 0.02 = 0.041 ok; third refused
    p.generate("b", tmp_path / "b", width=1280, height=720, seed=8)
    with pytest.raises(BudgetExceeded):
        p.generate("c", tmp_path / "c", width=1280, height=720, seed=9)


def test_recraft_flagged_no_training(tmp_path, monkeypatch):
    monkeypatch.setenv("STUDIO_IMAGE_BUDGET_USD", "1")
    p = OpenRouterImageProvider("recraft/recraft-v4-styles-pro",
                                transport=lambda b: {"data": [{"b64_json": _png()}], "usage": {"cost": 0.1}})
    r = p.generate("x", tmp_path / "a", width=1280, height=720, seed=1, transparent=True)
    assert "no_training" in r.meta["flags"] and r.meta["transparent"] is False
