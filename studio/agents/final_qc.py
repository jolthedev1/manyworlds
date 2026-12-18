"""Final QC on the rendered video. Every issue names the stage a fix goes back to."""

from __future__ import annotations

import re
import subprocess
from collections import Counter
from pathlib import Path

from ..audio import measure_loudness
from ..ledger import RightsLedger
from ..schemas.channel import ChannelBible
from ..schemas.ledger import LicenseType
from ..schemas.qc import Issue, QCReport, Severity, Stage
from ..frames import scan
from ..schemas.graphics import GraphicLayer, layer
from ..schemas.shotlist import (GENERATED_TYPES, REAL_MEDIA_TYPES, CameraMove, Energy, ShotList, ShotType,
                                SyncEvent)
from ..schemas.voice import DirectedScript, WordAlignment

COUNTING = {"big_number", "number_callout", "ticker", "comparison", "hero_number"}


def visual_shares(sl: ShotList) -> dict[str, float]:
    """Share of runtime by what is on screen (duration-weighted).

    text_card: a card-layer component (title, quote, list, big number) with no media under it.
    graphic: any coded graphic, composited or not. real: licensed media. stylized: generated."""
    total = sl.duration or 1.0
    acc = {"text_card": 0.0, "graphic": 0.0, "composited_graphic": 0.0, "real_media": 0.0, "stylized": 0.0}
    for b in sl.beats:
        d = b.duration
        if b.shot.type == ShotType.motion_graphic and b.shot.graphic:
            acc["graphic"] += d
            has_media = bool(b.backdrop_asset.uri) if b.asset.uri else b.shot.backdrop is not None
            if has_media:
                acc["composited_graphic"] += d
            elif layer(b.shot.graphic.component.value) == GraphicLayer.card:
                acc["text_card"] += d
        elif b.shot.type in REAL_MEDIA_TYPES:
            acc["real_media"] += d
        elif b.shot.type in GENERATED_TYPES:
            acc["stylized"] += d
    return {k: round(v / total, 3) for k, v in acc.items()}


def source_mix(sl: ShotList) -> dict[str, float]:
    """v1.2: share of runtime by where the final picture came from (after fallbacks).
    graphics includes the evidence kit and any text card; text_card is also reported alone."""
    total = sl.duration or 1.0
    acc = {"real_broll": 0.0, "ai": 0.0, "ai_video": 0.0, "graphics": 0.0}
    for b in sl.beats:
        t, d = b.shot.type, b.duration
        if t in REAL_MEDIA_TYPES:
            acc["real_broll"] += d
        elif t in GENERATED_TYPES:
            acc["ai"] += d
            if t == ShotType.ai_i2v:
                acc["ai_video"] += d
        else:
            acc["graphics"] += d
    out = {k: round(v / total, 3) for k, v in acc.items()}
    out["text_card"] = visual_shares(sl)["text_card"]
    return out


def check_source_mix(sl: ShotList, bible: ChannelBible) -> tuple[list[Issue], dict[str, float]]:
    m, mix = bible.source_mix, source_mix(sl)
    strategy = bible.media_strategy.value.replace("_", "-")
    issues = []
    for key, rng, label in (("real_broll", m.real_broll, "real B-roll"), ("ai", m.ai, "AI stills + video"),
                            ("graphics", m.graphics, "graphics + evidence")):
        v = mix[key]
        if not rng.min - 1e-9 <= v <= rng.max + 1e-9:
            # a real-world story told mostly without real pictures is not a style choice: it fails
            far_short = (key == "real_broll" and bible.media_strategy.value == "authentic_led"
                         and v < rng.min * REAL_SHORTFALL)
            issues.append(Issue(check="source_mix", severity=Severity.major if far_short else Severity.advisory,
                                send_back_to=Stage.assets if far_short else Stage.shot_list,
                                message=f"{label} is {v:.0%} of runtime (the {strategy} guide is {rng.min:.0%}-{rng.max:.0%})",
                                repair=_mix_repair(key, v, rng, sl)))
    if mix["text_card"] > m.max_text_card:
        issues.append(Issue(check="source_mix", severity=Severity.advisory, send_back_to=Stage.shot_list,
                            message=f"text cards are {mix['text_card']:.0%} of runtime (guide: up to {m.max_text_card:.0%})",
                            repair="composite the cards over footage (backdrop) or turn them into overlays on media beats"))
    planned = {}
    for b in sl.beats:
        if b.source_class:
            planned[b.source_class.value] = planned.get(b.source_class.value, 0.0) + b.duration / (sl.duration or 1)
    return issues, {**{f"mix_{k}": v for k, v in mix.items()},
                    **{f"planned_{k}": round(v, 3) for k, v in planned.items()}}


def _mix_repair(key: str, v: float, rng, sl: ShotList) -> str:
    """Name the beats a fix would touch, cheapest first."""
    fell_back = [b.id for b in sl.beats if b.source_class and b.source_class.value == "real_broll"
                 and b.shot.type not in REAL_MEDIA_TYPES]
    if key == "real_broll" and v < rng.min:
        if fell_back:
            return (f"{len(fell_back)} planned real-footage beats fell back ({', '.join(fell_back[:8])}): re-source them "
                    "with story-specific queries or more providers before re-planning the edit")
        return "the plan itself is light on real footage: review whether more beats show real-world subjects"
    if key == "ai" and v > rng.max and fell_back:
        return f"most of the excess is fallback stills on {', '.join(fell_back[:8])}: fix sourcing, not the plan"
    return "acceptable if it serves the story; otherwise re-plan the beats whose source class is over-used"


def _media_file_frame(path: Path):
    import cv2
    if path.suffix.lower() in (".mp4", ".mov", ".webm", ".mkv"):
        cap = cv2.VideoCapture(str(path))
        n = int(cap.get(cv2.CAP_PROP_FRAME_COUNT) or 0)
        cap.set(cv2.CAP_PROP_POS_FRAMES, max(0, n // 2))
        ok, img = cap.read()
        cap.release()
        return img if ok else None
    return cv2.imread(str(path))


def check_sourced_media(sl: ShotList, bible: ChannelBible, ledger: RightsLedger, library=None) -> tuple[list[Issue], dict]:
    """v1.2: watermarks on sourced media; the same asset in another video of this channel;
    licences still to verify before publishing."""
    from ..sourcing.library import dhash_img, hamming_hex
    from ..sourcing.watermark import detect
    issues, review, credits, n = [], [], [], 0
    for b in sl.beats:
        for a, what in ((b.asset, ""), (b.backdrop_asset, " backdrop")):
            if not a.uri or a.uri.startswith("graphic://") or not a.ledger_id:
                continue
            e = ledger.get(a.ledger_id)
            if e is None or e.license_type in (LicenseType.generated, LicenseType.owned):
                continue
            n += 1
            img = _media_file_frame(Path(a.uri))
            if img is not None:
                wm = detect(img)
                if wm.flagged:
                    issues.append(Issue(check="watermark", severity=Severity.major, beat_id=b.id, at_seconds=b.start,
                                        send_back_to=Stage.assets,
                                        message=f"{b.id}{what}: possible watermark ({wm.where}) in sourced media"))
            if getattr(e, "license_status", None) == "confirmed":
                # Licence confirmed from the provider's own records: nothing to verify; CC BY / BY-SA
                # still need the credit in the video description (it is also burned in on screen).
                if e.license_type in (LicenseType.cc_by, LicenseType.cc_by_sa):
                    credits.append(f"{b.id}{what}: credit in description: {e.attribution_text or e.source_name}")
            elif e.review_note or not e.verified:
                review.append(f"{b.id}{what}: {e.source_name} - {e.review_note or 'licence not yet verified by a person'}")
            if library is not None and img is not None:
                dh = dhash_img(img)
                for it in library.items:
                    others = library.used_by_channel(it, bible.id, exclude_video=sl.video_id)
                    if not others:
                        continue
                    same = (e.content_sha256 and it.get("sha256") == e.content_sha256) or \
                        (it.get("provider_key") and e.provider and it.get("provider_key") == f"{e.provider}:{e.provider_asset_id}") or \
                        hamming_hex(dh, it.get("dhash")) <= 6
                    if same and not bible.source_mix.allow_reuse_in_channel:
                        issues.append(Issue(check="duplicate_in_channel", severity=Severity.major, beat_id=b.id,
                                            send_back_to=Stage.assets,
                                            message=f"{b.id}{what}: same asset already used in {', '.join(others)}"))
                        break
    for r in review[:40]:
        issues.append(Issue(check="licence_review", severity=Severity.minor, send_back_to=Stage.assets, message=r))
    for r in credits[:40]:
        issues.append(Issue(check="attribution", severity=Severity.minor, send_back_to=Stage.assets, message=r))
    return issues, {"sourced_assets": n, "licences_to_verify": len(review), "credits_required": len(credits)}


def visual_changes(sl: ShotList) -> float:
    """Cuts, plus half credit for a camera move or overlay inside a beat."""
    n = float(len(sl.beats))
    for b in sl.beats:
        if b.shot.camera.move != CameraMove.static:
            n += 0.5
        if b.shot.overlay:
            n += 0.5
    return n


def check_visual_language(sl: ShotList, bible: ChannelBible, script: DirectedScript | None = None) -> list[Issue]:
    """v1.1: documentary, not slides. Shares vs the bible, edit grammar, cues, word-synced counts."""
    issues: list[Issue] = []
    tg = bible.visual_targets
    sh = visual_shares(sl)
    if sh["text_card"] > tg.max_text_card_share:
        issues.append(Issue(check="text_card_share", severity=Severity.advisory, send_back_to=Stage.shot_list,
                            message=f"full-screen text cards are {sh['text_card']:.0%} of runtime (max {tg.max_text_card_share:.0%})"))
    if sh["graphic"] > tg.max_graphic_share:
        issues.append(Issue(check="graphic_share", severity=Severity.advisory, send_back_to=Stage.shot_list,
                            message=f"graphics are {sh['graphic']:.0%} of runtime (max {tg.max_graphic_share:.0%})"))
    runs: list[list] = []
    for b in sl.beats:
        if runs and runs[-1][0].energy == b.energy:
            runs[-1].append(b)
        else:
            runs.append([b])
    for run in runs:
        avg = sum(b.duration for b in run) / len(run)
        if run[0].energy == Energy.high and avg > tg.high_energy_max_avg_shot:
            issues.append(Issue(check="edit_grammar", severity=Severity.advisory, beat_id=run[0].id, at_seconds=run[0].start,
                                send_back_to=Stage.shot_list,
                                message=f"high-energy run {run[0].id}-{run[-1].id} averages {avg:.1f}s per shot "
                                        f"(max {tg.high_energy_max_avg_shot:.1f}s)"))
        if run[0].energy == Energy.hold:
            for b in run:
                if b.duration < tg.hold_min_shot:
                    issues.append(Issue(check="edit_grammar", severity=Severity.advisory, beat_id=b.id, at_seconds=b.start,
                                        send_back_to=Stage.shot_list,
                                        message=f"hold {b.id} is only {b.duration:.1f}s (min {tg.hold_min_shot:.1f}s)"))
    for b in sl.beats:
        comps = ([b.shot.graphic.component.value] if b.shot.graphic else []) + \
            [o.graphic.component.value for o in b.shot.graphic_overlays]
        if any(c in COUNTING for c in comps) and not any(sp.event == SyncEvent.land for sp in b.sync):
            issues.append(Issue(check="sync_count", severity=Severity.minor, beat_id=b.id, at_seconds=b.start,
                                send_back_to=Stage.shot_list, message=f"{b.id}: count-up does not land on a spoken word"))
    if script is not None:
        from .director import cue_problems
        for p in cue_problems(sl, script):
            issues.append(Issue(check="visual_cue", severity=Severity.minor, send_back_to=Stage.shot_list, message=p))
    return issues


def check_graphic_provenance(sl: ShotList) -> list[Issue]:
    """v1.3: factual graphics must be tied to a source; illustration must not pose as evidence."""
    from ..schemas.editorial import MediaRole
    from ..schemas.shotlist import Provenance
    issues: list[Issue] = []
    for b in sl.beats:
        graphics = ([(b.shot.graphic, b.start)] if b.shot.graphic else []) + \
                   [(o.graphic, b.start + (o.at or 0.0)) for o in b.shot.graphic_overlays]
        for g, at in graphics:
            what = g.component.value
            if g.provenance == Provenance.unsourced:
                src = g.props.get("source")
                issues.append(Issue(
                    check="graphic_provenance", severity=Severity.major, beat_id=b.id, at_seconds=round(at, 2),
                    send_back_to=Stage.shot_list,
                    message=f"{what} shows data with {'a provisional source' if src else 'no source'}"
                            f"{f' ({src!r})' if src else ''}",
                    repair=f"verify the figures in {b.id} and set props.source to the document they come from; or, "
                           f"if they only show the shape of an idea, set provenance 'illustrative' (labelled on screen)"))
            elif g.provenance == Provenance.illustrative and b.editorial and \
                    b.editorial.media_role == MediaRole.authentic_evidence:
                issues.append(Issue(
                    check="graphic_provenance", severity=Severity.minor, beat_id=b.id, at_seconds=round(at, 2),
                    send_back_to=Stage.shot_list,
                    message=f"{b.id} is meant as evidence but its {what} is illustrative",
                    repair=f"use real, sourced figures in {b.id}, or treat the beat as explanation rather than evidence"))
    return issues


def check_graphic_figures(sl: ShotList, figures: list[str]) -> list[Issue]:
    """v1.6: numbers drawn on screen must be numbers the dossier verified (data_grounding.figures)."""
    from ..data_grounding import graphic_figure_problems
    items = []
    for b in sl.beats:
        gs = ([b.shot.graphic] if b.shot.graphic else []) + [o.graphic for o in b.shot.graphic_overlays]
        items += [(b.id, g.component.value, g.props) for g in gs]
    return [Issue(check="graphic_figures", severity=Severity.major, beat_id=p.split(":")[0], send_back_to=Stage.shot_list,
                  message=p, repair="use the dossier's verified figure, or build the chart from its dataset (chart_for)")
            for p in graphic_figure_problems(items, figures)]


def check_empty_charts(sl: ShotList) -> list[Issue]:
    """v1.7: a data_ref chart whose data never arrived would render as empty axes."""
    return [Issue(check="empty_chart", severity=Severity.blocker, beat_id=b.id, at_seconds=b.start,
                  send_back_to=Stage.assets, message=f"{b.id}: line chart has no data",
                  repair="fetch its data_ref again, or give the series by hand")
            for b in sl.beats
            if b.shot.graphic is not None and b.shot.graphic.component.value == "line_chart"
            and not b.shot.graphic.props.get("series")]


STAND_IN_PROVIDERS = {"placeholder"}
REAL_SHORTFALL = 0.5  # authentic-led: real footage under half the guide's minimum is a major issue


def check_stand_ins(sl: ShotList) -> list[Issue]:
    """Stand-in plates exist so the pipeline can run without keys. They are never publishable."""
    out = []
    for b in sl.beats:
        for what, a in (("picture", b.asset), ("backdrop", b.backdrop_asset)):
            if a.generation is not None and a.generation.provider in STAND_IN_PROVIDERS:
                out.append(Issue(check="stand_in_media", severity=Severity.blocker, beat_id=b.id, at_seconds=b.start,
                                 send_back_to=Stage.assets,
                                 message=f"{b.id}: {what} is a test stand-in plate, not real or generated media",
                                 repair="source real media for it (more providers or a licensed library), or set "
                                        "an image model if the beat is meant to be generated"))
    return out


def check_plan(sl: ShotList, alignment: WordAlignment, bible: ChannelBible, ledger: RightsLedger) -> list[Issue]:
    from ..editorial.modality import check_generated_honesty
    issues: list[Issue] = (check_graphic_provenance(sl) + check_empty_charts(sl) + check_stand_ins(sl)
                           + check_generated_honesty(sl))
    for p in ledger.check(sl):
        issues.append(Issue(check="rights_ledger", severity=Severity.blocker, message=p, send_back_to=Stage.assets,
                            beat_id=p.split(":")[0]))
    # cuts never land inside a word, unless the editor asked for a J/L cut on the previous beat
    for prev, b in zip(sl.beats, sl.beats[1:], strict=False):
        if prev.picture_offset:
            continue
        for w in alignment.words:
            if w.start + 0.02 < b.start < w.end - 0.02:
                issues.append(Issue(check="sync", severity=Severity.major, beat_id=b.id, at_seconds=b.start,
                                    message=f"cut at {b.start:.2f}s lands inside '{w.word}'", send_back_to=Stage.shot_list))
                break
    minutes = sl.duration / 60
    rate = visual_changes(sl) / minutes if minutes else 0
    target = bible.pacing.min_visual_changes_per_minute
    if rate < target:
        issues.append(Issue(check="visual_change_rate", severity=Severity.advisory, send_back_to=Stage.shot_list,
                            message=f"{rate:.1f} visual changes/min, target {target:.0f}"))
    max_len = bible.pacing.avg_shot_seconds * 2.5
    for b in sl.beats:
        if b.duration > max_len:
            issues.append(Issue(check="shot_length", severity=Severity.advisory, beat_id=b.id, at_seconds=b.start,
                                message=f"{b.duration:.1f}s shot (max {max_len:.1f}s)", send_back_to=Stage.shot_list))
    hook = [b for b in sl.beats if b.start < bible.pacing.hook_seconds]
    if hook:
        avg = sum(b.duration for b in hook) / len(hook)
        if avg > bible.pacing.hook_shot_seconds * 1.5:
            issues.append(Issue(check="hook_pacing", severity=Severity.advisory, send_back_to=Stage.shot_list,
                                message=f"hook averages {avg:.1f}s per shot (target {bible.pacing.hook_shot_seconds:.1f}s)"))
    types = Counter(b.shot.type.value for b in sl.beats)
    top, n = types.most_common(1)[0]
    if n / len(sl.beats) > 0.6 and len(sl.beats) >= 6:
        issues.append(Issue(check="shot_variety", severity=Severity.minor, send_back_to=Stage.shot_list,
                            message=f"{n}/{len(sl.beats)} beats are {top}"))
    return issues


def _probe_duration(path: Path) -> float:
    r = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(path)],
                       capture_output=True, text=True, check=True)
    return float(r.stdout.strip())


def black_segments(path: Path, min_s: float = 0.5) -> list[tuple[float, float]]:
    r = subprocess.run(["ffmpeg", "-hide_banner", "-nostats", "-i", str(path), "-vf",
                        f"blackdetect=d={min_s}:pix_th=0.08", "-an", "-f", "null", "-"], capture_output=True, text=True,
                       check=True)  # an unreadable render must not pass as "no black frames"
    return [(float(a), float(b)) for a, b in re.findall(r"black_start:([\d.]+) black_end:([\d.]+)", r.stderr)]


def check_render(video: Path, sl: ShotList, alignment: WordAlignment) -> tuple[list[Issue], dict[str, float]]:
    issues: list[Issue] = []
    dur = _probe_duration(video)
    metrics = {"duration_s": dur}
    if abs(dur - sl.duration) > 0.25:
        issues.append(Issue(check="duration", severity=Severity.major, send_back_to=Stage.render,
                            message=f"render is {dur:.2f}s, shot list {sl.duration:.2f}s"))
    if dur + 0.05 < alignment.duration - 0.6:
        issues.append(Issue(check="voice_cut_off", severity=Severity.blocker, send_back_to=Stage.render,
                            message="video ends before the voiceover"))
    loud = measure_loudness(video)
    metrics.update(loud)
    if abs(loud["lufs"] + 14) > 1.0:
        issues.append(Issue(check="loudness", severity=Severity.major, send_back_to=Stage.render,
                            message=f"integrated loudness {loud['lufs']:.1f} LUFS, target -14"))
    if loud["true_peak"] > -0.9:
        issues.append(Issue(check="true_peak", severity=Severity.major, send_back_to=Stage.render,
                            message=f"true peak {loud['true_peak']:.1f} dBTP, max -1"))
    for a, b in black_segments(video):
        issues.append(Issue(check="black_frames", severity=Severity.major, send_back_to=Stage.assets,
                            at_seconds=a, message=f"black from {a:.1f}s to {b:.1f}s"))
    return issues, metrics


def check_frames(video: Path, bible: ChannelBible) -> tuple[list[Issue], dict[str, float], dict]:
    """Slide detector (fails the render over the channel threshold) and dead-frame detector."""
    tg = bible.visual_targets
    r = scan(video)
    issues = []
    if r["slide_share"] > tg.max_slide_frames_share:
        issues.append(Issue(check="slide_detector", severity=Severity.blocker, send_back_to=Stage.shot_list,
                            message=f"{r['slide_share']:.0%} of sampled frames are full-screen text on a flat "
                                    f"background (max {tg.max_slide_frames_share:.0%})"))
    for a, b in r["dead_runs"]:
        if b - a >= tg.max_dead_seconds:
            issues.append(Issue(check="dead_frames", severity=Severity.major, send_back_to=Stage.shot_list,
                                at_seconds=a, message=f"near-empty/dark frames {a:.2f}-{b:.2f}s"))
    dead_frames = sum(1 for f in r["frames"] if f.dead)
    metrics = {"slide_frame_share": r["slide_share"], "dead_frames": float(dead_frames),
               "dead_runs": float(len(r["dead_runs"])), "longest_dead_s": r["longest_dead_s"]}
    return issues, metrics, r


def final_qc(video: Path, sl: ShotList, alignment: WordAlignment, bible: ChannelBible, ledger: RightsLedger, *,
             script: DirectedScript | None = None, llm=None, workdir: Path | None = None, library=None,
             figures: list[str] | None = None) -> QCReport:
    issues = check_plan(sl, alignment, bible, ledger) + check_visual_language(sl, bible, script)
    if figures is not None:
        issues += check_graphic_figures(sl, figures)
    mix_issues, mix_metrics = check_source_mix(sl, bible)
    src_issues, src_metrics = check_sourced_media(sl, bible, ledger, library)
    issues += mix_issues + src_issues
    render_issues, metrics = check_render(video, sl, alignment)
    metrics["visual_changes_per_min"] = round(visual_changes(sl) / (sl.duration / 60), 2)
    metrics.update({f"share_{k}": v for k, v in visual_shares(sl).items()})
    frame_issues, frame_metrics, _ = check_frames(video, bible)
    metrics.update(frame_metrics)
    metrics.update(mix_metrics)
    metrics.update(src_metrics)
    rel_issues, rel_metrics = check_relevance(llm, video, sl, bible, workdir)
    issues += rel_issues
    metrics.update(rel_metrics)
    return QCReport.from_issues(sl.video_id, Stage.final_qc, issues + render_issues + frame_issues, metrics)


def check_relevance(llm, video: Path, sl: ShotList, bible: ChannelBible, workdir: Path | None = None) -> tuple[list[Issue], dict]:
    """Vision: does each beat's picture show what its words say? A failed check is an issue, never a pass."""
    issues: list[Issue] = []
    metrics: dict = {}
    if llm is None:
        metrics["relevance_mean"] = -1.0  # not run: no vision model configured
        return issues, metrics
    from .judges import relevance
    try:
        verdicts = relevance(llm, video, sl, (workdir or video.parent) / "relevance")
    except Exception as e:  # noqa: BLE001 - never pass silently: the cut needs a person's look instead
        verdicts = {}
        metrics["relevance_error"] = str(e)[:200]
        issues.append(Issue(check="relevance", severity=Severity.major, send_back_to=Stage.assets,
                            message=f"the vision relevance check could not run ({str(e)[:120]}); "
                                    "a person must check that every picture matches its words"))
    scores = [v.score for v in verdicts.values()]
    metrics["relevance_mean"] = round(sum(scores) / len(scores), 3) if scores else -1.0
    if scores and metrics["relevance_mean"] < bible.visual_targets.min_relevance:
        issues.append(Issue(check="relevance", severity=Severity.major, send_back_to=Stage.shot_list,
                            message=f"mean shot relevance {metrics['relevance_mean']:.2f} "
                                    f"(min {bible.visual_targets.min_relevance:.2f})"))
    by_class: dict[str, list[float]] = {}
    for b in sl.beats:
        if b.id in verdicts:
            by_class.setdefault(b.shot.type.value, []).append(verdicts[b.id].score)
    for k, v in by_class.items():
        metrics[f"relevance_{k}"] = round(sum(v) / len(v), 3)
    for bid, v in verdicts.items():
        if v.watermark_or_logo:
            issues.append(Issue(check="watermark", severity=Severity.major, beat_id=bid, send_back_to=Stage.assets,
                                message=f"{bid}: watermark or overlay (stock stamp, channel bug, burned-in caption) seen by the vision check"))
        if v.score < 0.4:
            issues.append(Issue(check="relevance", severity=Severity.minor, beat_id=bid, send_back_to=Stage.assets,
                                message=f"{bid}: picture doesn't match the words ({'; '.join(v.problems)[:160]})"))
    return issues, metrics
