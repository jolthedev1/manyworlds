"""Gold set v1: strong passages and their automatically degraded twins, one per failure mode we keep shipping.

A qualified judge must prefer the original. The modes are the audit's findings (SCRIPT_AUDIT.md 4.7):
flattened (de-specified), hype/cliche, info-dump (angle front-loaded), spoiled loop (question answered at once),
number fog, protagonist removed, template tics, "and then" chronology. History pairs add the known outcomes in
git: ep01 v3 beat ep01 v1; ep02 final beat the generic baseline 8:0; the audit's rewrite beat ep02's open 8:0.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import Path

from ..script_engine import text as T

REPO = Path(__file__).resolve().parents[2]


@dataclass
class Seed:
    id: str
    text: str
    names: list[str]  # protagonist name terms, longest first
    question: str  # a sentence in text that opens the main question
    answer: str  # the sentence that answers it (spoils the loop)
    summary: str  # an info-dump of the whole angle
    fog: str  # a sentence stacking figures
    role: str = "the customer"  # what the protagonist becomes when the person is removed


def _paras(path: str, start: int, end: int) -> str:
    p = REPO / path
    if not p.exists():
        return ""
    ps = [x.strip() for x in re.split(r"\n\s*\n", p.read_text()) if x.strip()]
    return "\n\n".join(ps[start:end])


def _rewrite_vo() -> str:
    p = REPO / "docs/audit/ep02_rewrite_first90s.md"
    if not p.exists():
        return ""
    body = p.read_text().split("## 2.", 1)[-1].split("## 3.", 1)[0]
    paras, cur = [], []
    for line in body.splitlines():
        if not line.startswith(">"):
            continue
        t = line[1:].strip()
        if t:
            cur.append(t)
        elif cur:
            paras.append(" ".join(cur))
            cur = []
    if cur:
        paras.append(" ".join(cur))
    return fact_safe("\n\n".join(paras))


# The audit rewrite (docs/audit/ep02_rewrite_first90s.md) invented one scene detail the fact gate refuses: no source
# has an agent declining to print a boarding pass (facts_verified.md, script_fixes.md item 5). Every use of the
# rewrite (gold set, style exemplar) goes through this, so the engine never learns from or reuses the invention.
FACT_SAFE = [
    ("The agent doesn't hand him a boarding pass. The agent hands him a letter.",
     "At the counter, the airline hands him a letter."),
]


def fact_safe(text: str) -> str:
    for bad, good in FACT_SAFE:
        text = text.replace(bad, good)
    return text


def seeds() -> list[Seed]:
    out = []
    rw = _rewrite_vo().strip()
    if rw:
        out.append(Seed("ep02rw", rw, ["Steve Rothstein", "Rothstein"],
                        "Three words in it decided everything.",
                        "The three words were: if American determines.",
                        "This is a story about how American Airlines sold a lifetime pass in nineteen eighty-one because it "
                        "was cheaper than borrowing, how a customer named Steve Rothstein used it for thirty million miles, "
                        "and how the airline revoked it for fraud using paragraph twelve of the contract, which said it "
                        "could revoke the pass if American determined there was fraud, while its AAdvantage miles program "
                        "can be changed at any time.",
                        "The pass cost two hundred and fifty thousand dollars in nineteen eighty-one, rose to six hundred "
                        "thousand in nineteen ninety and one point zero one million in nineteen ninety-three, while the prime "
                        "rate fell from eighteen point eight seven percent to six percent."))
    e1 = _paras("examples/ep01_airline_bank/script_lab_v3/final.txt", 0, 3)
    if e1:
        out.append(Seed("ep01v3", e1, ["Scott Kirby", "Kirby"],
                        "So why would Goldman Sachs lend billions against a loyalty program in the middle of a pandemic, "
                        "and what did Kirby have to promise to get the money?",
                        "Because the program was worth more than the airline, and Kirby promised the banks the program itself.",
                        "This is the story of how United pledged its MileagePlus program as collateral for a five billion "
                        "dollar loan in twenty twenty, because the program, valued at twenty-two billion dollars, was worth "
                        "more than the whole airline's stock, since banks buy miles for two cents and the airline pays one.",
                        "United valued the program at twenty-two billion dollars, twelve times its two thousand nineteen "
                        "earnings of one point eight billion, against a market value of eleven point five billion and a "
                        "loan of five billion at roughly six point five percent.", role="the chief executive"))
    e2 = _paras("examples/ep02_aairpass/script_lab/final.txt", 17, 21)
    if e2:
        out.append(Seed("ep02inv", e2, ["Steven Rothstein", "Rothstein"],
                        "So it did what companies do with a promise they can't afford.",
                        "It used paragraph twelve, the fraud clause, to revoke his pass.",
                        "In short: American's revenue integrity team found Rothstein had booked empty companion seats "
                        "under fake names like Bag Rothstein, and used paragraph twelve to revoke his pass for fraud.",
                        "He had made three thousand and nine reservations, cancelled two thousand five hundred and "
                        "twenty-three, cost one million dollars a year, against three hundred and fifty thousand paid, "
                        "at nineteen percent interest."))
    return out


CLICHES = ["Little did he know, ", "But here's the catch: ", "In a shocking turn of events, ", "Buckle up, because ",
           "And this is where it gets crazy: ", "Believe it or not, "]
TICS = ["Now sit in his chair for a second.", "If you have miles, this is about you.",
        "What happened next, the record I've seen doesn't say.", "Think of it as a central bank, with a drinks cart."]


def _sents(text: str) -> list[list[str]]:
    return [T.sentences(" ".join(p.split())) for p in re.split(r"\n\s*\n", text) if p.strip()]


def _join(ps: list[list[str]]) -> str:
    return "\n\n".join(" ".join(p) for p in ps if p)


def flattened(s: Seed) -> str:
    t = s.text
    for n in s.names:
        t = t.replace(n, "a man")
    t = re.sub(r"\b(?:(?:one|two|three|four|five|six|seven|eight|nine|ten|eleven|twelve|thirteen|fourteen|fifteen|"
               r"sixteen|seventeen|eighteen|nineteen|twenty|thirty|forty|fifty|sixty|seventy|eighty|ninety|hundred|"
               r"thousand|million|billion|point|and)[ ,-]*){2,}", "a lot of ", t, flags=re.I)
    t = re.sub(r"\b(?:Chicago O'Hare|O'Hare|Goldman Sachs|Morgan Stanley|Barclays|Heathrow|London)\b", "a big city", t)
    t = re.sub(r"[\"\u201c][^\"\u201d]+[\"\u201d]", "something", t)
    return re.sub(r"\s+([,.])", r"\1", t)


def hype(s: Seed) -> str:
    ps = _sents(s.text)
    k = 0
    for p in ps:
        for i in range(0, len(p), 2):
            p[i] = CLICHES[k % len(CLICHES)] + p[i][0].lower() + p[i][1:]
            k += 1
    ps[-1].append("And what happened next will absolutely blow your mind.")
    return _join(ps)


def info_dump(s: Seed) -> str:
    return s.summary + "\n\n" + s.text


def spoiled(s: Seed) -> str:
    if s.question in s.text:
        return s.text.replace(s.question, s.question + " " + s.answer, 1)
    return s.text + " " + s.answer


def fog(s: Seed) -> str:
    ps = _sents(s.text)
    ps[0].insert(min(2, len(ps[0])), s.fog)
    if len(ps) > 1:
        ps[1].append(s.fog)
    return _join(ps)


def no_protagonist(s: Seed) -> str:
    t = s.text
    for n in s.names:
        t = t.replace(n + "'s", s.role + "'s").replace(n, s.role)
    t = re.sub(r"(?<=[.!?] )He\b|^He\b", s.role[0].upper() + s.role[1:], t, flags=re.M)
    t = re.sub(r"\bhe\b", s.role, t)
    return t


def tics(s: Seed) -> str:
    ps = _sents(s.text)
    for k, tic in enumerate(TICS):
        ps[min(k, len(ps) - 1)].append(tic)
    return _join(ps)


def and_then(s: Seed) -> str:
    ps = _sents(s.text)
    for p in ps:
        for i, x in enumerate(p):
            x2 = re.sub(r"^(?:But|So|And|Because|Yet|Now)\s+", "", x)
            if i == 0 or x2 != x:
                p[i] = "And then " + x2[0].lower() + x2[1:]
    return _join(ps)


MODES = {"flattened": flattened, "hype": hype, "info_dump": info_dump, "spoiled_loop": spoiled, "number_fog": fog,
         "protagonist_removed": no_protagonist, "template_tics": tics, "and_then": and_then}


def degraded_pairs():
    from .judging import GoldPair
    out = []
    for s in seeds():
        for m, fn in MODES.items():
            bad = fn(s)
            if bad.strip() and bad != s.text:
                out.append(GoldPair(id=f"{s.id}.{m}", mode=m, good=s.text, bad=bad))
    return out


def _head(path: str, words: int = 260) -> str:
    p = REPO / path
    if not p.exists():
        return ""
    out, n = [], 0
    for para in re.split(r"\n\s*\n", p.read_text().strip()):
        out.append(" ".join(para.split()))
        n += len(para.split())
        if n >= words:
            break
    return "\n\n".join(out)


def history_pairs():
    from .judging import GoldPair
    out = []
    pairs = [("hist.ep01_v3_vs_v1", "examples/ep01_airline_bank/script_lab_v3/final.txt", "examples/ep01_airline_bank/script.txt"),
             ("hist.ep02_final_vs_generic", "examples/ep02_aairpass/script_lab/final.txt",
              "examples/ep02_aairpass/script_lab/drafts/generic.txt")]
    for gid, good, bad in pairs:
        g, b = _head(good), _head(bad)
        if g and b:
            out.append(GoldPair(id=gid, mode="history", good=g, bad=b))
    rw = next((s for s in seeds() if s.id == "ep02rw"), None)
    orig = _head("examples/ep02_aairpass/script_lab/final.txt", 230)
    if rw and orig:
        out.append(GoldPair(id="hist.ep02_rewrite_vs_final_open", mode="history", good=rw.text, bad=orig))
    return out
