"""Sourcing report for one run: source mix vs the bible, hit rate per provider, candidates
reviewed per beat, cost by category, fallbacks and why, flagged beats, ledger entries.

    python scripts/sourcing_report.py runs/airlines_v3 --video biz-0001 --out deliverables/v12
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def pct(x):
    return f"{x:.0%}" if isinstance(x, (int, float)) else str(x)


def build(run: Path, vid: str, bible_path: Path) -> tuple[dict, str]:
    s = json.loads((run / "videos" / vid / "run_summary.json").read_text())
    bible = json.loads(bible_path.read_text())
    tgt = bible.get("source_mix", {})
    m = s["qc_metrics"]
    outcomes = s["sourcing"]["outcomes"]
    prov: dict[str, dict] = {}
    for o in outcomes:
        for name, st in o.get("stats", {}).items():
            p = prov.setdefault(name, {"beats_searched": 0, "beats_with_results": 0, "queries": 0, "results": 0,
                                       "license_rejected": 0, "previews": 0, "tech_rejected": 0, "ranked": 0, "won": 0,
                                       "errors": []})
            p["beats_searched"] += 1
            p["beats_with_results"] += 1 if st["results"] else 0
            for k in ("queries", "results", "license_rejected", "previews", "tech_rejected", "ranked", "won"):
                p[k] += st[k]
            for e in st["errors"]:
                if e not in p["errors"] and len(p["errors"]) < 4:
                    p["errors"].append(e)
        if o["status"] == "library":
            lp = prov.setdefault("library (cache)", {"beats_searched": 0, "won": 0})
            lp["won"] += 1
    searched = [o for o in outcomes if o["status"] != "flagged"]
    for name, p in prov.items():
        if "beats_searched" in p and p["beats_searched"]:
            p["hit_rate"] = round(p["won"] / p["beats_searched"], 3)
    data = {
        "video": vid, "run": str(run), "duration_s": s["duration_s"], "beats": s["beats"],
        "mix": {k.replace("mix_", ""): v for k, v in m.items() if k.startswith("mix_")},
        "planned": {k.replace("planned_", ""): v for k, v in m.items() if k.startswith("planned_")},
        "targets": tgt, "providers": prov, "skipped_sources": s["sourcing"]["skipped_sources"],
        "http_mode": s["sourcing"]["http"],
        "beats_sourced": sum(o["status"] in ("sourced", "library") for o in outcomes),
        "beats_searched": len(searched),
        "avg_candidates_seen_per_beat": round(sum(o["candidates_seen"] for o in searched) / max(1, len(searched)), 1),
        "avg_candidates_reviewed_per_beat": round(sum(o["candidates_reviewed"] for o in searched) / max(1, len(searched)), 1),
        "ranking_methods": sorted({o["method"] for o in searched if o["method"]}),
        "cost_by_category": s["cost_by_category"], "fallbacks": s["fallbacks"], "route_downgrades": s["route"].get("reasons", {}),
        "needs_review": s["needs_review"], "qc_passed": s["qc_passed"],
        "qc_issues": [f"{i['severity']}: {i['check']}: {i['message']}" for i in s["qc_issues"]],
        "ledger": s["ledger"],
        "outcomes": [{k: o[k] for k in ("beat_id", "status", "reason", "score", "method", "queries", "candidates_seen",
                                        "candidates_reviewed", "rejections")} | {"winner": (o["candidate"] or {}).get("title")}
                     for o in outcomes],
    }
    L = [f"# Sourcing report: {vid}", "",
         f"Run `{run}` · {s['duration_s']} s · {s['beats']} beats · sources: {', '.join(s['sourcing']['sources']) or 'none'}"
         f" · HTTP: {data['http_mode']} · ranking: {', '.join(data['ranking_methods']) or '-'}", ""]
    if data["skipped_sources"]:
        L += ["Skipped sources: " + "; ".join(f"**{k}**: {v}" for k, v in data["skipped_sources"].items()), ""]
    L += ["## Source mix (share of runtime, after fallbacks)", "", "| | Planned | Achieved | Target |", "|---|---|---|---|"]
    rows = [("Real B-roll", "real_broll", tgt.get("real_broll")), ("AI stills + video", "ai", tgt.get("ai")),
            ("  of which AI video", "ai_video", None), ("Graphics + evidence", "graphics", tgt.get("graphics")),
            ("Full-screen text cards", "text_card", {"max": tgt.get("max_text_card")})]
    plan_map = {"real_broll": data["planned"].get("real_broll", 0), "ai": data["planned"].get("ai_still", 0) + data["planned"].get("ai_video", 0),
                "ai_video": data["planned"].get("ai_video", 0), "graphics": data["planned"].get("graphic", 0) + data["planned"].get("evidence", 0),
                "text_card": None}
    for label, k, t in rows:
        tt = "" if not t else (f"≤{pct(t['max'])}" if "min" not in t else f"{pct(t['min'])}–{pct(t['max'])}")
        L.append(f"| {label} | {pct(plan_map[k]) if plan_map[k] is not None else '–'} | {pct(data['mix'].get(k, 0))} | {tt} |")
    L += ["", "## Providers", "", "| Provider | Beats searched | Queries | Results | Licence rejected | Previews | Tech rejected | Won | Hit rate | Errors |",
          "|---|---|---|---|---|---|---|---|---|---|"]
    for name, p in prov.items():
        L.append(f"| {name} | {p.get('beats_searched', '–')} | {p.get('queries', '–')} | {p.get('results', '–')} | "
                 f"{p.get('license_rejected', '–')} | {p.get('previews', '–')} | {p.get('tech_rejected', '–')} | {p['won']} | "
                 f"{pct(p['hit_rate']) if 'hit_rate' in p else '–'} | {'; '.join(p.get('errors', []))[:160]} |")
    L += ["", f"Beats sourced: **{data['beats_sourced']} of {data['beats_searched']}** searched. "
          f"Candidates per beat: {data['avg_candidates_seen_per_beat']} found, {data['avg_candidates_reviewed_per_beat']} reviewed (preview + checks).", ""]
    L += ["## Cost by category", "", "| Category | USD |", "|---|---|"] + \
         [f"| {k} | {v:.4f} |" for k, v in data["cost_by_category"].items()]
    L += ["", "## Fallbacks", ""]
    L += [f"- **{f['beat']}**: {f['from']} → {f['to']}: {f['reason']}" for f in data["fallbacks"]] or ["- none"]
    L += [f"- **{b}** (router): {r}" for b, r in data["route_downgrades"].items()]
    if data["needs_review"]:
        L += ["", "## Flagged for a person", ""] + [f"- **{b}**: {r}" for b, r in data["needs_review"].items()]
    L += ["", "## Per beat", "", "| Beat | Status | Winner | Score | Seen / reviewed | Why |", "|---|---|---|---|---|---|"]
    for o in data["outcomes"]:
        L.append(f"| {o['beat_id']} | {o['status']} | {(o['winner'] or '')[:50]} | {o['score'] if o['score'] is not None else ''} | "
                 f"{o['candidates_seen']} / {o['candidates_reviewed']} | {o['reason'][:140]} |")
    L += ["", "## Ledger (third-party assets)", "", "| Beat | Source | Licence | Status | Creator | Review |", "|---|---|---|---|---|---|"]
    for e in data["ledger"]:
        if e["license_type"] in ("owned", "generated"):
            continue
        L.append(f"| {e['beat_id']} | [{e['source_name'][:40]}]({e['source_url']}) | {e['license_type']} {e['license_detail'][:40]} | "
                 f"{e.get('license_status') or '-'} | {(e.get('creator') or '')[:30]} | {(e.get('review_note') or '')[:90]} |")
    gen = [e for e in data["ledger"] if e["license_type"] in ("owned", "generated")]
    L += ["", f"Plus {len(gen)} owned/generated entries (coded graphics, stand-in/generated stills).", "",
          "## QC", "", f"Passed: **{data['qc_passed']}**", ""] + [f"- {i}" for i in data["qc_issues"]]
    return data, "\n".join(L) + "\n"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("run", type=Path)
    ap.add_argument("--video", default="biz-0001")
    ap.add_argument("--bible", type=Path, default=ROOT / "fixtures" / "channel_business.json")
    ap.add_argument("--out", type=Path, default=None)
    a = ap.parse_args()
    data, md = build(a.run, a.video, a.bible)
    out = a.out or a.run
    out.mkdir(parents=True, exist_ok=True)
    (out / "sourcing_report.json").write_text(json.dumps(data, indent=2, default=str))
    (out / "sourcing_report.md").write_text(md)
    print(md)


if __name__ == "__main__":
    main()
