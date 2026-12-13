"""Versioned registry of property adapters (adapters/registry.json, a canonical project file).

One active version per (property, kind, style/character). Promotion requires a passed eval (or an
explicit human override, recorded). Retraining creates version n+1 with a `parent` link; rollback
re-activates an earlier version. Image direction asks `active_for(style_id)`; nothing else stores
weights URLs.
"""

from __future__ import annotations

import json
from pathlib import Path

from ..schemas.lora import Adapter, AdapterKind, AdapterStatus

DEFAULT = Path(__file__).resolve().parents[2] / "adapters" / "registry.json"


class Registry:
    def __init__(self, path: Path = DEFAULT):
        self.path = Path(path)
        self.adapters: list[Adapter] = []
        if self.path.exists():
            self.adapters = [Adapter.model_validate(a) for a in json.loads(self.path.read_text()).get("adapters", [])]

    def save(self) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.path.write_text(json.dumps({"adapters": [a.model_dump(mode="json") for a in self.adapters]}, indent=2))

    def versions(self, adapter_id: str) -> list[Adapter]:
        return sorted((a for a in self.adapters if a.id == adapter_id), key=lambda a: a.version)

    def get(self, ref: str) -> Adapter:
        aid, _, v = ref.partition("@v")
        for a in self.adapters:
            if a.id == aid and (not v or a.version == int(v)):
                return a
        raise KeyError(ref)

    def add(self, a: Adapter) -> Adapter:
        prev = self.versions(a.id)
        if prev:
            a.version = prev[-1].version + 1
            a.parent = a.parent or prev[-1].ref
        self.adapters.append(a)
        return a

    def promote(self, ref: str, *, override_by: str | None = None) -> Adapter:
        a = self.get(ref)
        if not a.weights_url:
            raise ValueError(f"{ref}: no weights yet")
        if not (a.eval and a.eval.passed) and not override_by:
            raise ValueError(f"{ref}: eval not passed; promote with override_by=<who> to accept anyway")
        for other in self.adapters:
            if other.id == a.id and other.status == AdapterStatus.active:
                other.status = AdapterStatus.retired
        a.status = AdapterStatus.active
        if a.eval and a.eval.best_scale:
            a.recommended_scale = a.eval.best_scale
        if override_by:
            a.notes = (a.notes + f" | promoted without a passing eval by {override_by}").strip(" |")
        return a

    def rollback(self, adapter_id: str) -> Adapter:
        vs = self.versions(adapter_id)
        cur = next((a for a in vs if a.status == AdapterStatus.active), None)
        if cur is None:
            raise ValueError(f"{adapter_id}: nothing active")
        older = [a for a in vs if a.version < cur.version and a.weights_url]
        if not older:
            raise ValueError(f"{adapter_id}: no earlier version to roll back to")
        cur.status = AdapterStatus.retired
        older[-1].status = AdapterStatus.active
        return older[-1]

    def active_for(self, style_id: str | None = None, *, property_id: str | None = None,
                   kind: AdapterKind = AdapterKind.style, character: str | None = None) -> Adapter | None:
        for a in self.adapters:
            if a.status != AdapterStatus.active or a.kind != kind:
                continue
            if style_id and a.style_id != style_id:
                continue
            if property_id and a.property_id != property_id:
                continue
            if character and a.character != character:
                continue
            return a
        return None
