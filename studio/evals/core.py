"""The harness: metrics with a direction and a tolerance, committed baselines, the comparison, the trend history.

A suite returns `Case`s; each case is a list of `Metric`s. A metric is compared with the same metric in the
suite's baseline (fixtures/evals/baselines/<suite>.json):

    better="lower"   fail when value > baseline + tol       (findings, problems, misses)
    better="higher"  fail when value < baseline - tol       (recall, discrimination, fill)
    better="equal"   fail when |value - baseline| > tol     (instrument checks: counts that must not drift)

A move past the tolerance in the good direction is reported as `improved` (not a failure): run with
`--update-baseline` to lock it in. A metric with no baseline yet is `new`; a baseline metric the suite no longer
produces is `missing` (a failure: a check that silently stopped measuring is a regression too).
"""
from __future__ import annotations

import json
import os
import subprocess
import time
from dataclasses import asdict, dataclass, field
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
FIXTURES = ROOT / "fixtures" / "evals"
BASELINES = FIXTURES / "baselines"
HISTORY = Path(os.environ.get("STUDIO_EVALS_HISTORY") or ROOT / "data" / "evals" / "history.jsonl")


@dataclass
class Metric:
    name: str
    value: float
    better: str = "lower"       # lower | higher | equal
    tol: float = 0.0
    note: str = ""

    def __post_init__(self):
        if self.better not in ("lower", "higher", "equal"):
            raise ValueError(f"{self.name}: better must be lower, higher or equal")
        self.value = round(float(self.value), 4)


@dataclass
class Case:
    id: str
    metrics: list[Metric]
    info: dict = field(default_factory=dict)   # context for the report (not compared)

    def values(self) -> dict[str, float]:
        return {m.name: m.value for m in self.metrics}


@dataclass
class Row:
    case: str
    metric: str
    value: float | None
    base: float | None
    better: str
    tol: float
    status: str   # ok | improved | regressed | new | missing

    @property
    def failed(self) -> bool:
        return self.status in ("regressed", "missing")


def judge(value: float, base: float, better: str, tol: float) -> str:
    eps = 1e-9
    if better == "lower":
        return "regressed" if value > base + tol + eps else "improved" if value < base - tol - eps else "ok"
    if better == "higher":
        return "regressed" if value < base - tol - eps else "improved" if value > base + tol + eps else "ok"
    return "regressed" if abs(value - base) > tol + eps else "ok"


def compare(cases: list[Case], baseline: dict | None) -> list[Row]:
    base = (baseline or {}).get("cases", {})
    rows: list[Row] = []
    seen = set()
    for c in cases:
        b = base.get(c.id, {})
        for m in c.metrics:
            seen.add((c.id, m.name))
            if m.name not in b:
                rows.append(Row(c.id, m.name, m.value, None, m.better, m.tol, "new"))
                continue
            bv = float(b[m.name]["value"] if isinstance(b[m.name], dict) else b[m.name])
            rows.append(Row(c.id, m.name, m.value, bv, m.better, m.tol, judge(m.value, bv, m.better, m.tol)))
    ran = {c.id for c in cases}
    for cid, ms in base.items():
        if cid not in ran:
            continue  # a case skipped on purpose (e.g. --case) is not a missing metric
        for name, v in ms.items():
            if (cid, name) not in seen:
                bv = v["value"] if isinstance(v, dict) else v
                rows.append(Row(cid, name, None, bv, v.get("better", "lower") if isinstance(v, dict) else "lower",
                                v.get("tol", 0) if isinstance(v, dict) else 0, "missing"))
    return rows


# ------------------------------------------------------------------------------------------- baselines

def baseline_path(suite: str, root: Path | None = None) -> Path:
    return (root or BASELINES) / f"{suite}.json"


def load_baseline(suite: str, root: Path | None = None) -> dict | None:
    p = baseline_path(suite, root)
    return json.loads(p.read_text()) if p.exists() else None


def baseline_doc(suite: str, cases: list[Case], old: dict | None = None, only: set[str] | None = None) -> dict:
    """The baseline JSON for these cases. With `only`, the other cases of the old baseline are kept as they were."""
    out = {"suite": suite, "cases": dict((old or {}).get("cases", {})) if only else {}}
    for c in cases:
        out["cases"][c.id] = {m.name: {"value": m.value, "better": m.better, "tol": m.tol} for m in c.metrics}
    out["cases"] = dict(sorted(out["cases"].items()))
    return out


def write_baseline(suite: str, doc: dict, root: Path | None = None) -> Path:
    p = baseline_path(suite, root)
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(doc, indent=1, sort_keys=False) + "\n")
    return p


def baseline_diff(old: dict | None, new: dict) -> list[str]:
    """Readable lines: every metric added, removed or changed between two baseline docs."""
    lines = []
    oc, nc = (old or {}).get("cases", {}), new.get("cases", {})
    for cid in sorted(set(oc) | set(nc)):
        a, b = oc.get(cid, {}), nc.get(cid, {})
        for name in sorted(set(a) | set(b)):
            av = a.get(name, {}).get("value") if name in a else None
            bv = b.get(name, {}).get("value") if name in b else None
            if name not in a:
                lines.append(f"  + {cid}.{name} = {bv}")
            elif name not in b:
                lines.append(f"  - {cid}.{name} (was {av})")
            elif av != bv or a[name].get("tol") != b[name].get("tol") or a[name].get("better") != b[name].get("better"):
                d = f" ({bv - av:+g})" if isinstance(av, (int, float)) and isinstance(bv, (int, float)) else ""
                lines.append(f"  ~ {cid}.{name}: {av} -> {bv}{d}")
    return lines


# ------------------------------------------------------------------------------------------- history

def git_rev() -> str:
    try:
        r = subprocess.run(["git", "rev-parse", "--short", "HEAD"], cwd=ROOT, capture_output=True, text=True,
                           check=False, timeout=5)
        dirty = subprocess.run(["git", "status", "--porcelain", "--untracked-files=no"], cwd=ROOT,
                               capture_output=True, text=True, check=False, timeout=10)
        return r.stdout.strip() + ("+dirty" if dirty.stdout.strip() else "")
    except (OSError, subprocess.SubprocessError):
        return ""


def append_history(suite: str, tier: int, cases: list[Case], rows: list[Row], seconds: float,
                   path: Path | None = None, usd: float = 0.0) -> Path:
    p = path or HISTORY
    p.parent.mkdir(parents=True, exist_ok=True)
    rec = {"t": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()), "rev": git_rev(), "suite": suite, "tier": tier,
           "seconds": round(seconds, 2), "usd": round(usd, 4), "passed": not any(r.failed for r in rows),
           "metrics": {c.id: c.values() for c in cases}}
    with p.open("a") as f:
        f.write(json.dumps(rec) + "\n")
    return p


def read_history(path: Path | None = None, suite: str | None = None) -> list[dict]:
    p = path or HISTORY
    if not p.exists():
        return []
    out = []
    for line in p.read_text().splitlines():
        try:
            r = json.loads(line)
        except ValueError:
            continue
        if suite is None or r.get("suite") == suite:
            out.append(r)
    return out


# ------------------------------------------------------------------------------------------- text

def _fmt(v) -> str:
    if v is None:
        return "-"
    return f"{v:g}" if isinstance(v, (int, float)) else str(v)


def render_rows(suite: str, rows: list[Row], seconds: float, *, verbose: bool = False) -> str:
    bad = [r for r in rows if r.failed]
    better = [r for r in rows if r.status == "improved"]
    new = [r for r in rows if r.status == "new"]
    head = (f"{suite}: {'FAIL' if bad else 'pass'} ({len(rows)} metrics, {len(bad)} regressed, {len(better)} improved, "
            f"{len(new)} new) in {seconds:.1f}s")
    lines = [head]
    for r in rows:
        if verbose or r.status != "ok":
            arrow = {"lower": "v", "higher": "^", "equal": "="}[r.better]
            lines.append(f"  {r.status:<9} {r.case}.{r.metric} {arrow} {_fmt(r.value)} (baseline {_fmt(r.base)}, "
                         f"tol {_fmt(r.tol)})")
    return "\n".join(lines)


def to_json(r: Row) -> dict:
    return asdict(r)
