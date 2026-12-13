"""Write JSON Schemas for every artifact type to schemas/ (the inter-agent contracts).

    python -m studio.schemas.export
"""

import json
from pathlib import Path

from . import ARTIFACT_TYPES
from .ledger import LedgerEntry
from .lora import Adapter, Dataset, EvalReport, TrainingConfig
from .packaging import PackagingSlate
from .property import PropertyBrief, PropertyIdentity
from .style import StyleCard

# Configuration and asset records that aren't per-video artifacts but are still shared contracts.
RECORD_TYPES = {"ledger_entry": LedgerEntry, "style_card": StyleCard, "property_brief": PropertyBrief,
                "property_identity": PropertyIdentity, "lora_dataset": Dataset, "lora_training_config": TrainingConfig,
                "lora_eval_report": EvalReport, "lora_adapter": Adapter,
                "packaging_slate": PackagingSlate}

OUT = Path(__file__).resolve().parents[2] / "schemas"


def export_all() -> dict[str, dict]:
    models = dict(ARTIFACT_TYPES) | RECORD_TYPES
    return {k: m.model_json_schema(by_alias=True) for k, m in sorted(models.items())}


if __name__ == "__main__":
    OUT.mkdir(exist_ok=True)
    for name, schema in export_all().items():
        (OUT / f"{name}.schema.json").write_text(json.dumps(schema, indent=2) + "\n")
    print(f"wrote {len(export_all())} schemas to {OUT}")
