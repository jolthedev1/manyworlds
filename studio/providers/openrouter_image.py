"""Image generation through OpenRouter's Images API (POST /api/v1/images/generations).

STUDIO_IMAGE=openrouter:<model-id>, e.g. openrouter:bytedance-seed/seedream-5-5. The key is injected by the
network proxy (OPENROUTER_API_KEY may hold a placeholder). Every response reports its own `usage.cost`,
which is logged and counted against a hard per-process budget:

    STUDIO_IMAGE_BUDGET_USD   live calls refuse to start once spent + estimate would exceed it (default 0:
                              no live generation unless someone set a budget; spending stays an explicit act)

Model allow-list: only models whose outputs we may use commercially (docs/research/THUMBNAIL_CRAFT.md §5.2).
Preview-status models and models whose terms bar commercial output are not listed. Outputs from Recraft are
usable but flagged `no_training` (its terms forbid training on them).
"""

from __future__ import annotations

import base64
import json
import os
import threading
import urllib.request
from pathlib import Path

from ..schemas.shotlist import Generation
from .base import GeneratedMedia, ImageProvider, ProviderNotConfigured

URL = "https://openrouter.ai/api/v1/images/generations"
# model -> (est USD per image at our sizes, supports transparent background, flags)
MODELS = {
    "bytedance-seed/seedream-5-5": (0.02, True, ()),
    "black-forest-labs/flux-3-1-image": (0.012, False, ()),
    "black-forest-labs/flux-3-image-klein": (0.01, False, ()),
    "openai/gpt-image-2.6-sunburst": (0.17, True, ()),
    "openai/gpt-image-2.6-flare": (0.06, True, ()),
    "openai/gpt-image-2": (0.04, False, ()),
    "qwen/qwen-image-3-pro": (0.04, False, ()),
    "krea/krea-2-large": (0.06, False, ()),
    "recraft/recraft-v4.1-pro": (0.21, False, ("no_training",)),
    "recraft/recraft-v4-styles-pro": (0.11, False, ("no_training",)),
}


class BudgetExceeded(RuntimeError):
    pass


class Budget:
    """Process-wide spend guard for image calls."""
    _lock = threading.Lock()
    spent = 0.0

    @classmethod
    def cap(cls) -> float:
        return float(os.environ.get("STUDIO_IMAGE_BUDGET_USD", "0") or 0)

    @classmethod
    def reserve(cls, est: float, cap: float | None = None) -> None:
        """`cap`: a caller's own cap (the plates stage's per-run cap) instead of STUDIO_IMAGE_BUDGET_USD."""
        with cls._lock:
            limit = cls.cap() if cap is None else cap
            if cls.spent + est > limit + 1e-9:
                raise BudgetExceeded(f"image budget: spent ${cls.spent:.3f} + est ${est:.3f} > cap ${limit:.2f} "
                                     + ("(STUDIO_IMAGE_BUDGET_USD)" if cap is None else "(the caller's cap)"))

    @classmethod
    def charge(cls, usd: float) -> None:
        with cls._lock:
            cls.spent += usd


def aspect(width: int, height: int) -> str:
    r = width / height
    best = min({"16:9": 16 / 9, "1:1": 1.0, "4:3": 4 / 3, "3:2": 1.5, "9:16": 9 / 16, "21:9": 21 / 9}.items(),
               key=lambda kv: abs(kv[1] - r))
    return best[0]


def _post(body: dict) -> dict:
    from ..spend import authorize
    authorize(f"openrouter image ({body.get('model', '?')})")
    req = urllib.request.Request(URL, data=json.dumps(body).encode(), method="POST", headers={
        "Authorization": f"Bearer {os.environ.get('OPENROUTER_API_KEY', 'proxy-injected')}",
        "Content-Type": "application/json", "X-Title": "studio"})
    with urllib.request.urlopen(req, timeout=300) as r:
        return json.loads(r.read())


class OpenRouterImageProvider(ImageProvider):
    name = "openrouter"

    def __init__(self, model: str, transport=None, budget_usd: float | None = None):
        if model not in MODELS:
            raise ProviderNotConfigured(f"openrouter image model {model!r} not on the commercial-use allow-list "
                                        f"({', '.join(MODELS)})")
        self.model = model
        self.transport = transport or _post
        self.est, self.alpha, self.flags = MODELS[model]
        self.budget_usd = budget_usd  # None: the process-wide STUDIO_IMAGE_BUDGET_USD

    def estimate_usd(self, width: int, height: int) -> float:
        return self.est

    def generate(self, prompt: str, out: Path, *, width: int, height: int, seed: int,
                 negative_prompt: str | None = None, style: str | None = None, transparent: bool = False,
                 references: list[str] | None = None, resolution: str = "2K") -> GeneratedMedia:
        Budget.reserve(self.est, self.budget_usd)
        body = {"model": self.model, "prompt": prompt + (f"\nAvoid: {negative_prompt}" if negative_prompt else ""),
                "aspect_ratio": aspect(width, height), "resolution": resolution, "n": 1, "seed": seed,
                "output_format": "png"}
        if transparent and self.alpha:
            body["background"] = "transparent"
        if references:
            body["input_references"] = [{"type": "image_url", "image_url": {"url": u}} for u in references]
        resp = self.transport(body)
        cost = float((resp.get("usage") or {}).get("cost") or self.est)
        Budget.charge(cost)
        from ..spend import record
        record(cost)
        data = (resp.get("data") or [{}])[0]
        if not data.get("b64_json"):
            raise RuntimeError(f"openrouter image: no image in response ({str(resp)[:200]})")
        out = Path(out).with_suffix(".png")
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_bytes(base64.b64decode(data["b64_json"]))
        gen = Generation(provider="openrouter", model=self.model, prompt=prompt, negative_prompt=negative_prompt,
                         seed=seed, params={k: v for k, v in body.items() if k not in ("prompt", "input_references")})
        return GeneratedMedia(path=out, generation=gen, cost_usd=cost,
                              meta={"flags": list(self.flags), "transparent": "background" in body})
