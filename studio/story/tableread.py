"""S5: the table read. Audience personas on several model families hear the script in 15-second windows, one
window at a time in one conversation (no lookahead), and say after each: how likely they are to keep going (an
ordinal 1-5, never a percent), why they would leave (house exit codes), what they are waiting to find out, and
what lost them. Read ordinally: the 1-5 values are mapped to probabilities only once real retention curves exist
(an isotonic fit; the hook is `calibrate`).

The worst windows go to repair: the author writes three rewrites of each, judges pick pairwise against the
original in context, and a rewrite is kept only if it wins AND the hard checks do not get worse.
"""

from __future__ import annotations

import json
import logging
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field

from ..script_engine.errors import BudgetExceeded
from . import textkit as K
from .models import family
from .schemas import DirectedScriptV4, WindowRead

log = logging.getLogger("studio.story.tableread")

READER_RULES = """You are this viewer, watching a faceless documentary on YouTube. You HEAR the narration once, in
15-second pieces, at normal speed. You cannot see what comes next. Be honest and harsh: most videos lose most viewers,
and you leave the moment it stops earning your attention. After each piece, answer as JSON:
  p_continue 1-5 (1 = I leave now, 2 = about to leave, 3 = drifting, 4 = engaged, 5 = I can't leave),
  exit_code if you'd leave or drift (CONFUSED, NUMBER_FOG, NO_QUESTION, SEEN_IT, SLOW, TONE, TEMPLATE, DOUBT) else "",
  open_questions: what you're waiting to find out, in your own words (0-3 short items),
  confusion: the phrase that lost you, or "",
  best_line: the best line in this piece, verbatim, or "".
Even if you'd have left, keep answering for the next piece as if you stayed."""


@dataclass
class Window:
    k: int
    start: int  # sentence index
    end: int  # exclusive
    t0: float
    t1: float
    text: str


def windows(s: DirectedScriptV4, words: int = 39) -> list[Window]:
    out, cur, n = [], [], 0
    for i, x in enumerate(s.sentences):
        cur.append(i)
        n += len(x.vo.split())
        if n >= words:
            out.append(cur)
            cur, n = [], 0
    if cur:
        if out and n < words / 2:
            out[-1] += cur
        else:
            out.append(cur)
    return [Window(k, ix[0], ix[-1] + 1, s.sentences[ix[0]].t_start, s.sentences[ix[-1]].t_end,
                   " ".join(s.sentences[i].vo for i in ix)) for k, ix in enumerate(out)]


@dataclass
class TableRead:
    windows: list[dict]
    readers: list[str]
    grid: dict[str, list[int | None]]  # reader -> p per window
    exits: dict[str, list[str]]
    reads: dict[str, list[dict]] = field(default_factory=dict)
    recall: dict = field(default_factory=dict)

    def mean(self) -> list[float]:
        out = []
        for k in range(len(self.windows)):
            vals = [g[k] for g in self.grid.values() if g[k] is not None]
            out.append(round(sum(vals) / len(vals), 2) if vals else 0.0)
        return out

    def worst(self, n: int, skip_first: bool = False) -> list[int]:
        m = self.mean()
        ex = [sum(1 for r in self.exits.values() if r[k]) for k in range(len(m))]
        ks = [k for k in range(len(m)) if m[k] > 0 and not (skip_first and k == 0)]
        return sorted(ks, key=lambda k: (m[k], -ex[k]))[:n]

    def best_lines(self, n: int = 5) -> list[str]:
        c: dict[str, int] = {}
        for rs in self.reads.values():
            for r in rs:
                b = (r or {}).get("best_line", "").strip()
                if len(b.split()) >= 3:
                    c[b] = c.get(b, 0) + 1
        return [b for b, _ in sorted(c.items(), key=lambda kv: -kv[1])[:n]]

    def to_dict(self) -> dict:
        return {"windows": self.windows, "readers": self.readers, "grid": self.grid, "exits": self.exits,
                "mean": self.mean(), "worst": self.worst(5), "best_lines": self.best_lines(), "recall": self.recall,
                "reads": self.reads, "note": "p_continue is ORDINAL (1-5); not a retention percentage"}


def personas() -> list[dict]:
    from studio import craft as house
    return house.load()["personas"]


def read(client, s: DirectedScriptV4, panel: list[str], n_personas: int, *, title: str, central_q: str = "",
         workers: int = 9, tag: str = "tableread") -> TableRead:
    ws = windows(s)
    ps = personas()[:n_personas]
    readers = [(p, m) for p in ps for m in panel]
    names = [f"{p['name']}@{family(m)}" for p, m in readers]
    probes = {min(range(len(ws)), key=lambda k: abs(ws[k].t1 - t)) for t in (180, 360)} | {len(ws) - 1}

    def one(args):
        (p, m), name = args
        msgs = [{"role": "system", "content": f"{READER_RULES}\n\nYOU: {p['name']}, {p['who']}\n\nYou clicked on a "
                                              f"video titled \"{title}\"."}]
        out: list[dict | None] = []
        for w in ws:
            q = f"Piece {w.k + 1} of {len(ws)} ({K.T.mmss(w.t0)}-{K.T.mmss(w.t1)}):\n{w.text}"
            if w.k in probes:
                q += "\n\n(Also: in open_questions, say exactly what you are waiting to find out.)"
            msgs.append({"role": "user", "content": q})
            try:
                r = client.chat(agent=f"{tag}.{p['name']}.{family(m)}.w{w.k:02d}", model=m, schema=WindowRead,
                                messages=list(msgs), effort="low", max_tokens=1200)
                d = r.model_dump()
            except BudgetExceeded:
                out += [None] * (len(ws) - len(out))
                break
            except Exception as e:  # noqa: BLE001
                log.warning("reader %s window %d: %s", name, w.k, str(e)[:160])
                d = None
            out.append(d)
            msgs.append({"role": "assistant", "content": json.dumps(d or {"p_continue": 3})})
        return name, out
    with ThreadPoolExecutor(workers) as ex:
        res = dict(ex.map(one, zip(readers, names)))
    grid = {n: [(r or {}).get("p_continue") for r in rs] for n, rs in res.items()}
    exits = {n: [(r or {}).get("exit_code", "") or "" for r in rs] for n, rs in res.items()}
    cq = K.content_words(central_q)
    recall = {}
    for k in sorted(probes):
        hits = tot = 0
        for rs in res.values():
            if k < len(rs) and rs[k]:
                tot += 1
                said = " ".join(rs[k].get("open_questions", []))
                hits += K.jaccard(K.content_words(said), cq) >= 0.12 or len(K.content_words(said) & cq) >= 2
        recall[K.T.mmss(ws[k].t1)] = {"named_central_question": hits, "readers": tot}
    return TableRead([{"k": w.k, "t0": w.t0, "t1": w.t1, "start": w.start, "end": w.end, "text": w.text} for w in ws],
                     names, grid, exits, reads=res, recall=recall)


def heatmap_svg(tr: TableRead) -> str:
    """Readers x windows, ordinal 1 (red) to 5 (green); exit codes as letters; mean row at the bottom."""
    cw, ch, left, top = 16, 18, 150, 30
    n = len(tr.windows)
    rows = tr.readers + ["MEAN"]
    W, H = left + cw * n + 20, top + ch * len(rows) + 40
    col = {1: "#c0392b", 2: "#e67e22", 3: "#f1c40f", 4: "#7dbb5a", 5: "#1e8449"}
    out = [f'<svg xmlns="http://www.w3.org/2000/svg" width="{W}" height="{H}" font-family="monospace" font-size="10">',
           f'<rect width="{W}" height="{H}" fill="white"/>',
           f'<text x="{left}" y="14">table read: p_continue per 15 s window (ordinal 1-5); letters = exit codes</text>']
    for k, w in enumerate(tr.windows):
        if k % 4 == 0:
            out.append(f'<text x="{left + k * cw}" y="{top - 4}">{K.T.mmss(w["t0"])}</text>')
    mean = tr.mean()
    for r, name in enumerate(rows):
        y = top + r * ch
        out.append(f'<text x="4" y="{y + 13}">{name}</text>')
        for k in range(n):
            v = round(mean[k]) if name == "MEAN" else tr.grid[name][k]
            fill = col.get(v, "#dddddd")
            out.append(f'<rect x="{left + k * cw}" y="{y}" width="{cw - 1}" height="{ch - 1}" fill="{fill}"/>')
            if name != "MEAN" and tr.exits[name][k]:
                out.append(f'<text x="{left + k * cw + 4}" y="{y + 13}" fill="white">{tr.exits[name][k][0]}</text>')
    out.append("</svg>")
    return "\n".join(out)


def heatmap_md(tr: TableRead) -> str:
    m = tr.mean()
    L = ["# Table read", "", "Ordinal attention (1 = leaves, 5 = can't leave) per 15-second window, read with no lookahead. "
         "Not a retention percentage.", "", f"Readers: {', '.join(tr.readers)}", "",
         "| Window | Time | Mean | Exits | Text |", "|---|---|---|---|---|"]
    for k, w in enumerate(tr.windows):
        ex = [e for r in tr.exits.values() for e in [r[k]] if e]
        bar = "#" * int(round(m[k] * 2))
        L.append(f"| {k + 1} | {K.T.mmss(w['t0'])} | {m[k]:.2f} {bar} | {', '.join(sorted(set(ex))) or ''} | "
                 f"{w['text'][:90].replace('|', '/')}... |")
    L += ["", "## Loop-recall probes", *[f"- {t}: {v['named_central_question']}/{v['readers']} readers named the central "
                                        "question" for t, v in tr.recall.items()], "", "## Best lines (protected from edits)",
          *[f"- {b}" for b in tr.best_lines()]]
    return "\n".join(L) + "\n"


def calibrate(ordinal_means: list[float], retention: list[float]):
    """Hook for real data: once >=3 videos have YouTube retention curves aligned to windows, fit an isotonic map
    from mean p_continue (1-5) to per-window continuation. Returns a function; until then, identity on rank."""
    pairs = sorted(zip(ordinal_means, retention))
    if len(pairs) < 10:
        return lambda x: x
    xs, ys = [p[0] for p in pairs], [p[1] for p in pairs]
    # pool-adjacent-violators
    blocks = [[y, 1] for y in ys]
    i = 0
    while i < len(blocks) - 1:
        if blocks[i][0] > blocks[i + 1][0]:
            a, b = blocks[i], blocks.pop(i + 1)
            a[0] = (a[0] * a[1] + b[0] * b[1]) / (a[1] + b[1])
            a[1] += b[1]
            i = max(0, i - 1)
        else:
            i += 1
    fitted = [b[0] for b in blocks for _ in range(b[1])]

    def f(x):
        k = min(range(len(xs)), key=lambda i: abs(xs[i] - x))
        return fitted[k]
    return f
