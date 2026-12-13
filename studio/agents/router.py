"""Asset router: one job per beat, with a source, a model and a retry cap, inside budget.

Rules:
- Priority per beat: real media (archival, stock, editorial) -> stylised AI still -> coded
  graphic. When nothing fits, the beat follows its fallback chain (default: AI still, then graphic).
- Graphics composited over media get a backdrop job (same priority, never a generated real entity).
- Real brands, logos and real people never fall back to generated images.
- AI video is for hero beats only; over budget it degrades to an AI still with parallax.
"""

from __future__ import annotations

from dataclasses import dataclass, field

from ..schemas.shotlist import GENERATED_TYPES as GEN, REAL_MEDIA_TYPES as REAL, Beat, CameraMove, ShotList, ShotType

DEFAULT_FALLBACK = [ShotType.ai_still, ShotType.motion_graphic]


@dataclass
class AssetJob:
    beat_id: str
    kind: str  # source_real | generate_still | generate_i2v | coded_graphic | parallax
    shot_type: ShotType
    query: str
    seconds: float
    est_usd: float
    max_retries: int
    fallback: list[ShotType] = field(default_factory=list)
    allow_generated: bool = True
    then_parallax: bool = False

    def to_payload(self) -> dict:
        d = self.__dict__.copy()
        d["shot_type"] = self.shot_type.value
        d["fallback"] = [f.value for f in self.fallback]
        return d


@dataclass
class RoutePlan:
    jobs: list[AssetJob]
    est_total_usd: float
    downgraded: list[str]
    reasons: dict[str, str] = field(default_factory=dict)  # v1.2: beat id -> why it was downgraded


def mentions_real_entity(beat: Beat) -> bool:
    return beat.shot.real_entity or beat.shot.type == ShotType.editorial


def hero_priority(beat: Beat, act_starts: set[int] = frozenset()) -> int:
    """How much a beat deserves AI motion: story role, act boundary, held energy and reveal purpose."""
    from ..schemas.editorial import EditorialPurpose
    score = {"hook": 4, "payoff": 4}.get(beat.role.value, 0)
    if beat.words.start in act_starts:
        score += 2
    if beat.energy.value == "hold":
        score += 2
    purposes = set(beat.editorial.purposes) if beat.editorial else set()
    if EditorialPurpose.reveal in purposes:
        score += 3
    elif EditorialPurpose.anticipation in purposes:
        score += 1
    return score


def route(shotlist: ShotList, *, budget_usd: float, still_usd: float, i2v_usd_per_s: float,
          i2v_available: bool, max_i2v_beats: int | None = None, max_i2v_usd: float | None = None) -> RoutePlan:
    jobs: list[AssetJob] = []
    for b in shotlist.beats:
        t = b.shot.type
        secs = b.duration
        real_entity = mentions_real_entity(b)
        if t in (ShotType.archival, ShotType.stock, ShotType.editorial):
            fb = b.shot.fallback or DEFAULT_FALLBACK
            if real_entity:
                fb = [f for f in fb if f not in (ShotType.ai_still, ShotType.ai_i2v)] or [ShotType.motion_graphic]
            jobs.append(AssetJob(b.id, "source_real", t, b.shot.prompt_or_query, secs, 0.0, 2, fb,
                                 allow_generated=not real_entity,
                                 then_parallax=b.shot.camera.move == CameraMove.parallax))
        elif t == ShotType.ai_still:
            jobs.append(AssetJob(b.id, "generate_still", t, b.shot.prompt_or_query, secs, still_usd, 3,
                                 b.shot.fallback or [ShotType.motion_graphic],
                                 then_parallax=b.shot.camera.move == CameraMove.parallax))
        elif t == ShotType.ai_i2v:
            jobs.append(AssetJob(b.id, "generate_i2v", t, b.shot.prompt_or_query, secs,
                                 still_usd + i2v_usd_per_s * secs, 2, [ShotType.ai_still]))
        elif t in (ShotType.motion_graphic, ShotType.map):
            jobs.append(AssetJob(b.id, "coded_graphic", t, b.shot.prompt_or_query, secs, 0.0, 1))
        elif t == ShotType.avatar:
            raise NotImplementedError("avatar beats are planned for a later phase")
        if b.shot.backdrop is not None:
            bd = b.shot.backdrop
            jobs.append(AssetJob(b.id, "backdrop", bd.type, bd.query, secs,
                                 0.0 if bd.type in REAL else still_usd, 2,
                                 [f for f in (bd.fallback or [ShotType.ai_still]) if not (bd.real_entity and f in GEN)],
                                 allow_generated=not bd.real_entity))
    downgraded, reasons = [], {}
    total = sum(j.est_usd for j in jobs)
    i2v = [j for j in jobs if j.kind == "generate_i2v"]

    def downgrade(j, why):
        nonlocal total
        total -= j.est_usd - still_usd
        j.kind, j.est_usd, j.then_parallax = "generate_still", still_usd, True
        downgraded.append(j.beat_id)
        reasons[j.beat_id] = why

    if not i2v_available:
        for j in i2v:
            downgrade(j, "no video provider: still + parallax")
        i2v = []
    # Hero caps from the bible: motion goes to the moments the viewer remembers (hook, reveal, payoff, act
    # starts, held beats) first; among equals, the shorter beat (cheaper motion) wins.
    by_id = {b.id: b for b in shotlist.beats}
    act_starts = {a.start_word for a in shotlist.acts}
    keep = sorted(i2v, key=lambda j: (-hero_priority(by_id[j.beat_id], act_starts), j.seconds))
    spend = 0.0
    for n, j in enumerate(keep):
        motion = j.est_usd - still_usd
        if max_i2v_beats is not None and n >= max_i2v_beats:
            downgrade(j, f"over the bible's {max_i2v_beats} AI-video beats: still + parallax")
        elif max_i2v_usd is not None and spend + motion > max_i2v_usd:
            downgrade(j, f"over the bible's ${max_i2v_usd:.2f} AI-video cap: still + parallax")
        else:
            spend += motion
    # Then the video budget: degrade AI video, longest first, until within budget.
    for j in sorted((j for j in jobs if j.kind == "generate_i2v"), key=lambda j: -j.seconds):
        if total <= budget_usd:
            break
        downgrade(j, f"over the ${budget_usd:.2f} budget: still + parallax")
    return RoutePlan(jobs, round(total, 4), downgraded, reasons)
