"""Marked-up scripts, measured in code.

Drafts are plain text with a light markup the writers use and the viewer never hears:

    # ACT 1: The coupon            a heading (not spoken)
    [[open:L1]] / [[close:L1]]     an open loop and where it pays off
    [[turn:T3]]                    a turn from the story bible lands here
    [[/hook]]                      the end of the cold open (~30 s)
    {{a cue for the picture}}      a visual note for the treatment (not spoken)

Everything here is deterministic: spoken text, timings at the channel's words per minute, ~20-second
chunks for the viewer panel, and the diagnostics every punch-up pass is shown.
"""

from __future__ import annotations

import re
import statistics
from dataclasses import dataclass, field

TAG = re.compile(r"\[\[\s*(open|close|turn|/hook)\s*(?::\s*([A-Za-z0-9_-]+))?\s*\]\]")
CUE = re.compile(r"\{\{.*?\}\}", re.S)
SENT = re.compile(r"(?<=[.?!])\s+")  # the splitter examples/*/make.py uses for captions

NUMBER_WORDS = {"zero", "one", "two", "three", "four", "five", "six", "seven", "eight", "nine", "ten", "eleven",
                "twelve", "thirteen", "fourteen", "fifteen", "sixteen", "seventeen", "eighteen", "nineteen", "twenty",
                "thirty", "forty", "fifty", "sixty", "seventy", "eighty", "ninety", "hundred", "thousand", "million",
                "billion", "trillion", "percent", "half", "point"}
SMALL = {"one", "two", "half"}  # too common to count as a figure on their own


def is_heading(line: str) -> bool:
    return line.lstrip().startswith("#")


def spoken(marked: str) -> str:
    """The words the narrator says: headings, tags and cues removed, paragraphs kept."""
    paras = []
    for para in re.split(r"\n\s*\n", marked.strip()):
        lines = [ln for ln in para.splitlines() if not is_heading(ln)]
        t = CUE.sub(" ", TAG.sub(" ", " ".join(lines)))
        t = re.sub(r"\s+([,.;:?!])", r"\1", re.sub(r"\s+", " ", t)).strip()
        if t:
            paras.append(t)
    return "\n\n".join(paras)


def sentences(text: str) -> list[str]:
    return [x.strip() for x in SENT.split(text.strip()) if x.strip()]


def word_list(text: str) -> list[str]:
    return text.split()


def mmss(seconds: float) -> str:
    s = int(round(seconds))
    return f"{s // 60}:{s % 60:02d}"


def parse_mmss(s: str) -> float | None:
    m = re.match(r"^\s*(\d+):(\d{1,2})", s or "")
    return int(m.group(1)) * 60 + int(m.group(2)) if m else None


@dataclass
class TagAt:
    kind: str
    id: str | None
    word: int
    t: float


def tags(marked: str, wpm: int) -> list[TagAt]:
    """Every tag with the spoken-word offset and time at which it sits."""
    out, n = [], 0
    body = "\n".join(ln for ln in marked.splitlines() if not is_heading(ln))
    body = CUE.sub(" ", body)
    pos = 0
    for m in TAG.finditer(body):
        n += len(TAG.sub(" ", body[pos:m.start()]).split())
        pos = m.end()
        out.append(TagAt(m.group(1), m.group(2), n, n * 60.0 / wpm))
    return out


# ---------------------------------------------------------------- chunks for the panel

@dataclass
class Chunk:
    id: str
    marked: str
    sep: str  # what follows this chunk when the script is put back together
    start: float
    end: float

    @property
    def spoken(self) -> str:
        return spoken(self.marked)


def _pieces(marked: str, max_words: int) -> list[tuple[str, str]]:
    """(marked text, separator) pieces: paragraphs, with long paragraphs split at sentences.
    Headings travel with the paragraph that follows them."""
    paras = [p for p in re.split(r"\n\s*\n", marked.strip()) if p.strip()]
    merged, carry = [], ""
    for p in paras:
        if all(is_heading(ln) or not ln.strip() for ln in p.splitlines()):
            carry += p.strip() + "\n"
            continue
        merged.append(carry + p.strip())
        carry = ""
    if carry and merged:
        merged[-1] += "\n" + carry.strip()
    out: list[tuple[str, str]] = []
    for p in merged:
        if len(spoken(p).split()) <= max_words:
            out.append((p, "\n\n"))
            continue
        head = "\n".join(ln for ln in p.splitlines() if is_heading(ln))
        body = " ".join(ln for ln in p.splitlines() if not is_heading(ln))
        sents = SENT.split(body.strip())
        groups, cur = [], []
        for s in sents:
            cur.append(s)
            if len(spoken(" ".join(cur)).split()) >= max_words // 2:
                groups.append(" ".join(cur))
                cur = []
        if cur:
            if groups and len(spoken(" ".join(cur)).split()) < max_words // 4:
                groups[-1] += " " + " ".join(cur)
            else:
                groups.append(" ".join(cur))
        for i, g in enumerate(groups):
            txt = (head + "\n" + g) if (i == 0 and head) else g
            out.append((txt, "\n\n" if i == len(groups) - 1 else " "))
    return out


def chunk(marked: str, wpm: int, seconds: float = 20.0) -> list[Chunk]:
    """~`seconds`-long chunks on paragraph (or sentence) boundaries."""
    target = max(20, int(seconds * wpm / 60))
    pieces = _pieces(marked, int(target * 1.6))
    chunks: list[Chunk] = []
    cur, cur_sep, n_words, t0 = "", "", 0, 0.0
    total = 0
    for txt, sep in pieces:
        cur += cur_sep + txt if cur else txt
        cur_sep = sep
        n_words += len(spoken(txt).split())
        if n_words >= target * 0.8:
            total += n_words
            chunks.append(Chunk(f"C{len(chunks) + 1:02d}", cur, sep, t0, total * 60.0 / wpm))
            t0, cur, n_words = total * 60.0 / wpm, "", 0
    if cur:
        if chunks and n_words < target * 0.35:
            last = chunks[-1]
            total += n_words
            chunks[-1] = Chunk(last.id, last.marked + last.sep + cur, cur_sep, last.start, total * 60.0 / wpm)
        else:
            total += n_words
            chunks.append(Chunk(f"C{len(chunks) + 1:02d}", cur, cur_sep, t0, total * 60.0 / wpm))
    return chunks


def join_chunks(chunks: list[Chunk]) -> str:
    return "".join(c.marked + (c.sep if i < len(chunks) - 1 else "\n") for i, c in enumerate(chunks))


# ---------------------------------------------------------------- diagnostics

@dataclass
class Diagnostics:
    words: int
    runtime: str
    sentences: int
    mean_len: float
    stdev_len: float
    longest: int
    hook_ends: str | None
    problems: list[str] = field(default_factory=list)
    events: list[str] = field(default_factory=list)

    def report(self) -> str:
        head = (f"{self.words} words, ~{self.runtime} at the channel pace; {self.sentences} sentences, mean "
                f"{self.mean_len} words (spread {self.stdev_len}), longest {self.longest}; hook ends at "
                f"{self.hook_ends or 'UNMARKED'}")
        probs = "\n".join(f"- {p}" for p in self.problems) or "- none"
        ev = ", ".join(self.events) or "none marked"
        return f"{head}\nStructure markers: {ev}\nProblems measured in code:\n{probs}"


def number_mentions(text: str) -> list[int]:
    """Word offsets where a spoken figure starts (a run of number words, ignoring lone 'one'/'two')."""
    ws = [re.sub(r"[^a-z-]", "", w.lower()) for w in text.split()]
    out, i = [], 0
    while i < len(ws):
        parts = ws[i].split("-")
        if parts and all(p in NUMBER_WORDS for p in parts if p) and ws[i]:
            j = i
            while j + 1 < len(ws) and ws[j + 1] and all(p in NUMBER_WORDS | {"and"} for p in ws[j + 1].split("-")):
                j += 1
            if j > i or ws[i] not in SMALL:
                out.append(i)
            i = j + 1
        else:
            i += 1
    return out


def diagnose(marked: str, *, wpm: int, banned: list[str], rehook_s: float = 45.0,
             extra: list[str] | None = None) -> Diagnostics:
    """`extra`: problems found elsewhere (the house lint) to report alongside these."""
    sp = spoken(marked)
    ss = sentences(sp)
    lens = [len(s.split()) for s in ss] or [0]
    n = sum(lens)
    tg = tags(marked, wpm)
    hook = next((t for t in tg if t.kind == "/hook"), None)
    d = Diagnostics(words=n, runtime=mmss(n * 60 / wpm), sentences=len(ss), mean_len=round(statistics.mean(lens), 1),
                    stdev_len=round(statistics.pstdev(lens), 1), longest=max(lens),
                    hook_ends=mmss(hook.t) if hook else None)
    d.events = [f"{t.kind}{':' + t.id if t.id else ''}@{mmss(t.t)}" for t in tg]
    p = d.problems
    low = sp.lower()
    if re.search(r"\d", sp):
        p.append("digits in the spoken text (spell numbers as they are said): "
                 + ", ".join(sorted(set(re.findall(r"\S*\d\S*", sp)))[:8]))
    if re.search(r"[$%€£&]", sp):
        p.append("symbols in the spoken text ($ % & ...): spell them")
    hits = [b for b in banned if re.search(r"(?<![a-z])" + re.escape(b) + r"(?![a-z])", low)]
    if hits:
        p.append(f"banned phrases: {', '.join(hits)}")
    notx = len(re.findall(r"\bNot an? [^.?!]{1,30}\. Not an? [^.?!]{1,30}\.", sp))
    if notx > 1:
        p.append(f"the 'Not X. Not Y.' pattern appears {notx} times (once at most)")
    if low.count("it turns out") > 1:
        p.append("'it turns out' more than once")
    qs = [s.endswith("?") for s in ss]
    if any(a and b for a, b in zip(qs, qs[1:])):
        p.append("rhetorical questions back to back")
    run = best = 0
    for L in lens:
        run = run + 1 if L <= 4 else 0
        best = max(best, run)
    if best > 3:
        p.append(f"{best} fragments (<=4 words) in a row")
    if len(ss) >= 8 and d.stdev_len < 3.5:
        p.append(f"monotone rhythm: sentence-length spread {d.stdev_len} words")
    if max(lens) > 38:
        p.append(f"a {max(lens)}-word sentence (hard to follow by ear)")
    openers = [s.split()[0].lower().strip(",.") for s in ss if s.split()]
    for i in range(len(openers) - 2):
        if openers[i] == openers[i + 1] == openers[i + 2]:
            p.append(f"three sentences in a row start with '{openers[i]}'")
            break
    para_ends = [sentences(par)[-1] for par in sp.split("\n\n") if sentences(par)]
    one_word = sum(len(s.split()) <= 2 for s in para_ends)
    if len(para_ends) >= 6 and one_word / len(para_ends) > 0.5:
        p.append(f"{one_word} of {len(para_ends)} paragraphs end on a one- or two-word line (a tic, vary it)")
    # figures: never three in ~10 seconds
    nm = number_mentions(sp.replace("\n", " "))
    win = int(10 * wpm / 60)
    dense = sorted({mmss(nm[i] * 60 / wpm) for i in range(len(nm) - 2) if nm[i + 2] - nm[i] <= win})
    if dense:
        p.append(f"three figures within ~10 s at {', '.join(dense[:6])}")
    # loops: the first loop opened is the central question (it stays open and closes last); the others
    # close in the order they opened, and at most two of them are open at once
    opened: list[str] = []
    central = next((t.id for t in tg if t.kind == "open" and t.id), None)
    for t in tg:
        if t.kind == "open" and t.id:
            opened.append(t.id)
            side = [x for x in opened if x != central]
            if len(side) > 2:
                p.append(f"{len(side)} loops open at once besides the central question at {mmss(t.t)} "
                         f"({', '.join(side)}); two at most")
        elif t.kind == "close" and t.id:
            if t.id not in opened:
                p.append(f"loop {t.id} closes at {mmss(t.t)} but was never opened before it")
                continue
            side = [x for x in opened if x != central]
            if t.id == central and side:
                p.append(f"the central question ({central}) closes at {mmss(t.t)} while {', '.join(side)} is still open")
            elif t.id != central and side and side[0] != t.id:
                p.append(f"loop {t.id} closes before {side[0]} (close loops in the order they opened)")
            opened.remove(t.id)
    for lid in opened:
        p.append(f"loop {lid} never closes")
    if not hook:
        p.append("no [[/hook]] marker: mark where the cold open ends")
    elif hook.t > 40:
        p.append(f"the cold open runs to {mmss(hook.t)} (aim for ~30 s)")
    # re-hook clock: a turn, open or close at least every `rehook_s`
    marks = sorted({0.0, *[t.t for t in tg if t.kind in ("open", "close", "turn")], n * 60 / wpm})
    gaps = [(a, b) for a, b in zip(marks, marks[1:]) if b - a > rehook_s]
    for a, b in gaps:
        p.append(f"no turn, open or close between {mmss(a)} and {mmss(b)} ({int(b - a)} s)")
    for x in extra or []:
        if x not in p:
            p.append(f"house lint: {x}")
    return d
