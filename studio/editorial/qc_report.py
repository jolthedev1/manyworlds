"""QC report for a rendered cut: the deterministic checks (cut_qc), the voice against the script, and
optionally the vision-model review (vision_qc), ranked into qc_report.md and qc_report.json.

    python -m studio.editorial.qc_report plan.json video.mp4 [--words words.json] [--script script.txt]
        [--audio mix.wav] [--public DIR] [--vision] [--vision-model claude-haiku-5-5] [--callbacks id,id]
        [--out DIR] [--no-ocr] [--no-pixels] [--no-plan-lint] [--layout | --layout-json FILE]
        [--sequence-vision]

--layout renders the renderer's layout probe (one settled frame per graphic beat) for the type floor, caption
collision and hierarchy checks; --layout-json reuses a sidecar. --sequence-vision adds one vision call per 60 s
window on a settled-frame sheet (repetition and monotony only; about $0.01 a window).

Exit status is 1 when any critical finding is present, so a render script can gate on it.
Set STUDIO_LLM_BUDGET_USD to cap the vision pass's spend; verdicts are cached under <out>/vision_cache.
"""
from __future__ import annotations

import argparse
import json
import sys
import time
from collections import Counter
from pathlib import Path

from .cut_qc import SEVERITY_RANK, Finding, check_cut, load_sidecars, load_words, script_vs_words


def mmss(t: float) -> str:
    return f"{int(t // 60)}:{t % 60:04.1f}"


def rank(findings: list[Finding]) -> list[Finding]:
    """Worst first: severity, then checks a viewer notices most, then time."""
    weight = {"captions": 0, "vision_contradiction": 0, "asset_reuse": 1, "graphic_fill": 1, "skinny_bars": 1,
              "blank_entry": 1, "blank_cut": 1, "number_sync": 1, "darkspace": 1, "figure_spoiler": 1, "term_sync": 1,
              "caption_collision": 1, "type_floor": 1, "text_repeat": 1, "diagram_no_change": 1, "two_accents": 1,
              "variety_gap": 2, "variety_window": 2, "variety_share": 2, "monotony_window": 2, "static_hold": 2,
              "change_cadence": 2, "hold_cap": 2, "back_to_back": 2, "hero_spacing": 2, "type_hierarchy": 2,
              "vision_relevance": 2, "document_hold": 2, "motion_artifacts": 2, "vision_slop": 2,
              "vision_sequence": 2, "legibility": 3, "caption_sync": 3}
    return sorted(findings, key=lambda f: (SEVERITY_RANK.get(f.severity, 3), weight.get(f.check, 4), f.at))


def render_md(plan: dict, video: Path, findings: list[Finding], reviews: dict | None, meta: dict) -> str:
    sev = Counter(f.severity for f in findings)
    by = Counter(f.check for f in findings)
    lines = [f"# QC report: {plan.get('video_id', video.stem)}", "",
             f"`{video.name}`, {plan['duration_frames'] / plan['fps']:.1f}s, {len(plan['beats'])} beats. "
             f"{sev.get('critical', 0)} critical, {sev.get('major', 0)} major, {sev.get('minor', 0)} minor.", "",
             "By check: " + ", ".join(f"{k} {v}" for k, v in by.most_common()), ""]
    st = meta.get("stats") or {}
    if st.get("variety"):
        v = st["variety"]
        lines += ["Variety: " + ", ".join(f"{k} {x:.0%}" for k, x in v.get("family_share", {}).items())
                  + f". Provenance by runtime: " + ", ".join(f"{k} {x:.0%}" for k, x in v.get("provenance_share", {}).items())
                  + f". Designed camera share {v.get('designed_camera_share', 0):.0%}; transitions {v.get('transitions')}.", ""]
    if st.get("pixels"):
        p = st["pixels"]
        lines += [f"Pixels: median picture-area occupancy {p['occupancy_median']:.0%}; frames under 25% "
                  f"{p['share_frames_occupancy_lt_25']:.0%}; change events {p['change_events_per_min']}/min.", ""]
    if meta.get("vision"):
        v = meta["vision"]
        lines += [f"Vision pass: model `{v['model']}`, {v['reviewed']} beats ({v['cached']} from cache), "
                  f"spend ${v['spend_usd']:.4f}" + (f", {v['errors']} errors" if v.get("errors") else ""), ""]
    lines += ["## Findings, worst first", "", "| # | sev | time | beat | check | what | fix |", "|---|---|---|---|---|---|---|"]
    esc = lambda s: str(s).replace("|", "\\|").replace("\n", " ")
    for i, f in enumerate(rank(findings), 1):
        lines.append(f"| {i} | {f.severity} | {mmss(f.at)} | {f.beat} | {f.check} | {esc(f.detail)} | {esc(f.fix)} |")
    if reviews:
        from .vision_qc import beat_score
        rows = [(bid, r) for bid, r in reviews.items() if r.get("review")]
        rows.sort(key=lambda x: beat_score(x[1]["review"]))
        lines += ["", "## Vision review by beat (worst first)", "",
                  "| beat | time | fit | legible | look | contradiction | slop | fix |", "|---|---|---|---|---|---|---|---|"]
        for bid, r in rows:
            v = r["review"]
            lines.append(f"| {bid} | {mmss(r['t'])} | {v['relevance']} | {v['legibility']} | {v['aesthetic']} | "
                         f"{esc(v['contradiction']) if v['contradicts'] else ''} | {esc('; '.join(v['slop_signs']))} | "
                         f"{esc(v['fix'])} |")
        errs = [(bid, r["error"]) for bid, r in reviews.items() if r.get("error")]
        if errs:
            lines += ["", "Not reviewed: " + "; ".join(f"{b} ({e[:80]})" for b, e in errs)]
    return "\n".join(lines) + "\n"


def run(plan_path: Path, video: Path, *, words: Path | None = None, script: Path | None = None,
        audio: Path | None = None, public: Path | None = None, vision: bool = False, vision_model: str | None = None,
        callbacks=(), out: Path | None = None, ocr: bool = True, pixels: bool = True, plan_lint: bool = True,
        layout: bool = False, layout_json: Path | None = None, sequence_vision: bool = False, log=print) -> dict:
    plan_path, video = Path(plan_path), Path(video)
    out = Path(out or video.parent / "qc")
    out.mkdir(parents=True, exist_ok=True)
    plan = json.loads(plan_path.read_text())
    t0 = time.time()
    if layout and layout_json is None:
        from .layout_qc import run_probe
        layout_json = out / "layout.json"
        log(f"[{time.time() - t0:5.1f}s] layout probe")
        run_probe(plan_path, layout_json, public=public or (plan_path.parent / "public"))
    stats: dict = {}
    findings = check_cut(plan_path, video, audio, words_json=words, public_dir=public, callbacks=callbacks, ocr=ocr,
                         pixels=pixels, plan_lint=plan_lint, layout_json=layout_json, stats=stats,
                         log=lambda m: log(f"[{time.time() - t0:5.1f}s] {m}"))
    w = load_words(words)
    script_text = Path(script).read_text() if script else ""
    if script_text and w:
        findings += script_vs_words(script_text, w)
    meta: dict = {"plan": plan_path.name, "video": video.name, "deterministic_seconds": round(time.time() - t0, 1),
                  "stats": stats}
    reviews = None
    if vision:
        from ..llm import llm_spent
        from .vision_qc import DEFAULT_MODEL, review_beats, vision_findings
        import os
        model = vision_model or os.environ.get("STUDIO_VISION_QC_MODEL", DEFAULT_MODEL)
        pub = public or (plan_path.parent / "public")
        before = llm_spent()
        reviews = review_beats(plan, video, w, script=script_text, sidecars=load_sidecars(plan["beats"], pub),
                               root=out, model=model, log=log)
        findings += vision_findings(reviews)
        meta["vision"] = {"model": model, "reviewed": sum(1 for r in reviews.values() if r.get("review")),
                          "cached": sum(1 for r in reviews.values() if r.get("cached")),
                          "errors": sum(1 for r in reviews.values() if r.get("error")),
                          "spend_usd": round(llm_spent() - before, 5)}
    if sequence_vision:
        from ..llm import llm_spent
        from .vision_qc import DEFAULT_MODEL, review_windows, sequence_findings
        import os
        model = vision_model or os.environ.get("STUDIO_VISION_QC_MODEL", DEFAULT_MODEL)
        before = llm_spent()
        windows = review_windows(plan, video, w, root=out, model=model, log=log)
        findings += sequence_findings(windows)
        meta["sequence_vision"] = {"model": model, "windows": len(windows),
                                   "spend_usd": round(llm_spent() - before, 5)}
    from .plan_lint import fold_root_causes
    findings = rank(fold_root_causes(findings))   # one finding per root cause; data['items'] keeps every beat
    report = {"meta": meta, "counts": dict(Counter(f.severity for f in findings)),
              "findings": [f.as_dict() for f in findings], "vision": reviews}
    (out / "qc_report.json").write_text(json.dumps(report, indent=1, default=str))
    (out / "qc_report.md").write_text(render_md(plan, video, findings, reviews, meta))
    return report


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="python -m studio.editorial.qc_report", description=__doc__.split("\n")[0])
    ap.add_argument("plan", type=Path)
    ap.add_argument("video", type=Path)
    ap.add_argument("--words", type=Path, help="word timings json ([[word, start, end], ...] or a WordAlignment)")
    ap.add_argument("--script", type=Path, help="the narration script (spoken form)")
    ap.add_argument("--audio", type=Path, help="the final mix wav (silent-tail check)")
    ap.add_argument("--public", type=Path, help="render public dir (clip sidecars); default <plan dir>/public")
    ap.add_argument("--vision", action="store_true", help="run the vision-model review")
    ap.add_argument("--vision-model", help="default STUDIO_VISION_QC_MODEL or claude-haiku-5-5")
    ap.add_argument("--callbacks", default="", help="beat ids allowed to repeat an earlier shot, comma separated")
    ap.add_argument("--out", type=Path, help="output dir (default <video dir>/qc)")
    ap.add_argument("--no-ocr", action="store_true", help="skip OCR checks (faster)")
    ap.add_argument("--no-pixels", action="store_true", help="skip the sampled pixel checks")
    ap.add_argument("--no-plan-lint", action="store_true", help="skip the plan-level variety/sync/palette checks")
    ap.add_argument("--layout", action="store_true", help="render the layout probe and run the type checks")
    ap.add_argument("--layout-json", type=Path, help="an existing layout probe sidecar (renderer/layout.mjs)")
    ap.add_argument("--sequence-vision", action="store_true", help="one vision call per 60 s window (monotony)")
    a = ap.parse_args(argv)
    rep = run(a.plan, a.video, words=a.words, script=a.script, audio=a.audio, public=a.public, vision=a.vision,
              vision_model=a.vision_model, callbacks=[c for c in a.callbacks.split(",") if c], out=a.out,
              ocr=not a.no_ocr, pixels=not a.no_pixels, plan_lint=not a.no_plan_lint, layout=a.layout,
              layout_json=a.layout_json, sequence_vision=a.sequence_vision)
    out = Path(a.out or a.video.parent / "qc")
    c = rep["counts"]
    print(f"{c.get('critical', 0)} critical, {c.get('major', 0)} major, {c.get('minor', 0)} minor -> {out / 'qc_report.md'}")
    return 1 if c.get("critical") else 0


if __name__ == "__main__":
    sys.exit(main())
