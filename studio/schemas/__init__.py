from .channel import ChannelBible, QualityBar, QualityCriterion
from .creative import (
    Claim,
    Dossier,
    FactCheckReport,
    IdeaCard,
    NicheCase,
    Outline,
    PackagingConcept,
    PairwiseVerdict,
    ScriptDraft,
    Source,
)
from .ledger import LedgerEntry, LicenseType
from .qc import AssetQC, Issue, QCReport, ReviewDecision, Severity, Stage
from .render_plan import RenderPlan
from .shotlist import Beat, Shot, ShotList, ShotType
from .voice import DirectedScript, WordAlignment

# Every artifact type agents exchange, by the name the artifact store uses.
ARTIFACT_TYPES = {
    "channel_bible": ChannelBible,
    "quality_bar": QualityBar,
    "niche_case": NicheCase,
    "idea_card": IdeaCard,
    "packaging": PackagingConcept,
    "dossier": Dossier,
    "outline": Outline,
    "script_draft": ScriptDraft,
    "fact_check": FactCheckReport,
    "directed_script": DirectedScript,
    "alignment": WordAlignment,
    "shot_list": ShotList,
    "render_plan": RenderPlan,
    "qc_report": QCReport,
    "review": ReviewDecision,
}

__all__ = [
    "ARTIFACT_TYPES", "AssetQC", "Beat", "ChannelBible", "Claim", "DirectedScript", "Dossier",
    "FactCheckReport", "IdeaCard", "Issue", "LedgerEntry", "LicenseType", "NicheCase", "Outline",
    "PackagingConcept", "PairwiseVerdict", "QCReport", "QualityBar", "QualityCriterion", "RenderPlan",
    "ReviewDecision", "ScriptDraft", "Severity", "Shot", "ShotList", "ShotType", "Source", "Stage",
    "WordAlignment",
]
