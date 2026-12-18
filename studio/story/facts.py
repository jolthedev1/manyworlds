"""The fact sheet the author works inside, and the hard fact rules it may never break.

Inputs (any subset): a facts file (the pipeline's facts.json, or a hand-written facts.md with '| F01 | ... |'
rows and a do-not-say list), a fact-check report (facts_verified.md: per-fact statuses VERIFIED-PRIMARY,
VERIFIED-SECONDARY, SNIPPET-ONLY, CONTRADICTED, CONFLICT, UNVERIFIABLE-HERE), and proposed fixes
(script_fixes.md). The verified status overrides the research status.

Hard rules come from three places, all fed to every writing call as rules (not suggestions) and checked again
on the final script:
- the do-not-say list (code: each quoted or obvious wording becomes a forbidden regex);
- every fact whose verified status is CONTRADICTED or CONFLICT, with the fact-check's correction;
- the fix list (script_fixes.md), compiled by a model of another family into rules with forbidden regexes
  (compile_rules); the compiled list is checkpointed so a rerun never recompiles it.
A sentence that cites a contradicted fact id is fine only if it uses the corrected wording; the final audit
(audit.py) and the fact gate (studio.factcheck) decide that.
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass, field
from pathlib import Path

from .schemas import RuleList

USABLE = {"VERIFIED-PRIMARY", "VERIFIED-SECONDARY", "PRIMARY", "PRESS", "SNIPPET-ONLY", "DERIVED", "SECONDARY",
          "UNVERIFIABLE-HERE", "CONFLICT"}
NEVER = {"UNVERIFIED", "DO-NOT-SAY"}


@dataclass
class Fact:
    id: str
    text: str
    status: str  # research status: PRIMARY / PRESS / SECONDARY / CONFLICT / DERIVED / UNVERIFIED
    verified: str = ""  # fact-check status, when a check exists
    note: str = ""
    source: str = ""
    quote: str = ""  # the source's supporting words (names, counts and phrases the fact row paraphrases away)

    @property
    def effective(self) -> str:
        return self.verified or self.status

    @property
    def weak(self) -> bool:
        return self.effective in ("SNIPPET-ONLY", "UNVERIFIABLE-HERE", "SECONDARY", "CONFLICT")

    @property
    def banned(self) -> bool:
        return self.effective in NEVER


@dataclass
class FactSheet:
    facts: dict[str, Fact] = field(default_factory=dict)
    do_not_say: list[str] = field(default_factory=list)
    rules: list[RuleList.Rule] = field(default_factory=list)
    raw_facts: str = ""
    raw_verified: str = ""
    raw_fixes: str = ""
    market: str = ""
    conflicts: list[str] = field(default_factory=list)  # where the research found sources disagreeing

    # ---- for prompts

    def prompt_block(self) -> str:
        L = ["FACT SHEET (cite ids; invent nothing; a fact's STATUS limits how you may use it)", ""]
        for f in self.facts.values():
            st = f.effective + (f" (research: {f.status})" if f.verified and f.verified != f.status else "")
            tail = f" NOTE: {f.note}" if f.note else ""
            q = " ".join(f.quote.split())
            words = f' SOURCE WORDS: "{q[:260]}{"..." if len(q) > 260 else ""}"' if q else ""
            L.append(f"{f.id} [{st}] {f.text}{words}{tail}")
        L += ["", "STATUS RULES", "- CONTRADICTED: use ONLY the corrected value in the note; the original wording is banned.",
              "- CONFLICT: use only the safe wording in the note.",
              "- SNIPPET-ONLY / UNVERIFIABLE-HERE / SECONDARY: may be spoken (attribute it), never shown on screen as a verbatim quote.",
              "- UNVERIFIED or DO NOT SAY: never use.", "", "DO-NOT-SAY LIST"]
        L += [f"- {d}" for d in self.do_not_say] or ["- (none)"]
        if self.conflicts:
            L += ["", "WHERE SOURCES DISAGREE (use one canonical value; say so once if it matters)"]
            L += [f"- {c}" for c in self.conflicts]
        if self.rules:
            L += ["", "HARD FACT RULES (from the fact check; breaking one fails the script)"]
            L += [f"- {r.id}: {r.rule}" for r in self.rules]
        if self.market:
            L += ["", "MARKET / SATURATION (what everyone else already says)", self.market]
        return "\n".join(L)

    def ids(self) -> set[str]:
        return set(self.facts)

    def unknown(self, ids: list[str]) -> list[str]:
        known = self.ids()
        return [i for i in ids if i and i not in known and not i.startswith("DERIVED")]

    def banned_ids(self) -> set[str]:
        return {f.id for f in self.facts.values() if f.banned}

    def forbidden(self) -> list[tuple[str, re.Pattern]]:
        """(rule id, regex) for every machine-checkable wording: compiled rules plus the do-not-say list."""
        out = []
        for r in self.rules:
            for pat in r.forbidden:
                try:
                    out.append((r.id, re.compile(pat, re.I)))
                except re.error:
                    continue
        for i, d in enumerate(self.do_not_say):
            for q in re.findall(r"[\"\u201c]([^\"\u201d]{3,60})[\"\u201d]", d):
                if len(q.split()) >= 2:  # a single quoted word ("London") is a topic, not a wording
                    out.append((f"DNS{i + 1}", re.compile(re.escape(q), re.I)))
        return out

    def facts_json(self) -> list[dict]:
        return [{"id": f.id, "fact": f.text, "status": f.status, "source_url": f.source} for f in self.facts.values()]


# ---------------------------------------------------------------- parsing

ROW = re.compile(r"^\|\s*(F\d+[a-z]?)\s*\|(.+)$")
VSTAT = re.compile(r"(VERIFIED-PRIMARY|VERIFIED-SECONDARY|SNIPPET-ONLY|CONTRADICTED|UNVERIFIABLE-HERE|CONFLICT)", re.I)


def _cells(line: str) -> list[str]:
    return [c.strip() for c in line.strip().strip("|").split("|")]


def parse_facts_md(md: str) -> tuple[dict[str, Fact], list[str], str]:
    facts: dict[str, Fact] = {}
    qcol = -1
    for line in md.splitlines():
        if line.startswith("|") and not ROW.match(line) and re.search(r"(?i)supporting|quote", line):
            hdr = [c.lower() for c in _cells(line)]
            qcol = next((i for i, c in enumerate(hdr) if "supporting" in c or "quote" in c), -1)
        m = ROW.match(line)
        if not m:
            continue
        cells = _cells(line)
        fid, text = cells[0], cells[1] if len(cells) > 1 else ""
        status_cell = cells[2] if len(cells) > 2 else ""
        st = next((s for s in ("UNVERIFIED", "CONFLICT", "PRIMARY", "PRESS", "SECONDARY", "DERIVED")
                   if s in status_cell.upper()), "SECONDARY")
        src = cells[3] if len(cells) > 3 else ""
        urls = re.findall(r"https?://[^\s)|;,]+", src)
        note = " ".join(re.findall(r"\*\*(Script wording|Do not say)[^*]*\*\*[:]?\s*([^|]*)", src) and
                        [x for pair in re.findall(r"\*\*((?:Script wording|Do not say)[^*]*)\*\*:?\s*([^|]*?)(?=\*\*|$)", src)
                         for x in pair] or [])
        quote = cells[qcol] if 0 <= qcol < len(cells) else ""
        facts[fid] = Fact(id=fid, text=re.sub(r"\*\*", "", text), status=st, note=note.strip(),
                          source=urls[0] if urls else "", quote=quote)
    dns: list[str] = []
    sec = re.search(r"^##+\s*Do-not-say list\s*$(.*?)(?=^##\s|\Z)", md, re.S | re.M | re.I)
    if sec:
        dns = [re.sub(r"^\s*[-*]\s*", "", x).strip() for x in sec.group(1).splitlines() if x.strip().startswith(("-", "*"))]
    mk = re.search(r"^##+\s*Market[^\n]*$(.*?)(?=^##\s|\Z)", md, re.S | re.M | re.I)
    return facts, dns, (mk.group(1).strip()[:2500] if mk else "")


def parse_conflicts_md(md: str) -> list[str]:
    sec = re.search(r"^##+\s*Conflicts\s*$(.*?)(?=^##\s|\Z)", md, re.S | re.M | re.I)
    return [re.sub(r"^\s*[-*]\s*", "", x).strip() for x in sec.group(1).splitlines()
            if x.strip().startswith(("-", "*"))] if sec else []


def parse_verified_md(md: str) -> dict[str, tuple[str, str]]:
    """{fact id: (status, note)} from a fact-check report: '### F06: ...' sections with a 'Status:' line, and
    '| F07 | **CONTRADICTED on basis** | notes |' table rows."""
    out: dict[str, tuple[str, str]] = {}
    for m in re.finditer(r"^###\s+(F\d+[a-z]?)\b[^\n]*\n(.*?)(?=^###\s|^##\s|\Z)", md, re.S | re.M):
        body = m.group(2)
        st = VSTAT.search(body)
        if st:
            out[m.group(1)] = (st.group(1).upper(), _squash(body)[:600])
    for line in md.splitlines():
        if not ROW.match(line):
            continue
        cells = _cells(line)
        if len(cells) < 3:
            continue
        st = VSTAT.search(cells[1])
        if st and cells[0] not in out:
            out[cells[0]] = (st.group(1).upper(), _squash(cells[2])[:600])
    return out


def _squash(s: str) -> str:
    return re.sub(r"\s+", " ", re.sub(r"\*\*", "", s)).strip()


def load(facts: Path | None = None, verified: Path | None = None, fixes: Path | None = None) -> FactSheet:
    fs = FactSheet()
    if facts and facts.exists():
        if facts.suffix == ".json":
            raw = json.loads(facts.read_text())
            for f in raw.get("facts", []):
                fs.facts[f["id"]] = Fact(id=f["id"], text=f.get("fact", ""), status=f.get("status", "SECONDARY"),
                                         note=f.get("note", ""), source=f.get("source_url", ""),
                                         quote=f.get("quote", "") or "")
            fs.do_not_say = list(raw.get("do_not_say", []))
            fs.conflicts = [str(c) for c in raw.get("conflicts", []) or []]
            fs.raw_facts = json.dumps(raw)[:60000]
        else:
            md = facts.read_text()
            fs.facts, fs.do_not_say, fs.market = parse_facts_md(md)
            fs.conflicts = parse_conflicts_md(md)
            fs.raw_facts = md
    if verified and verified.exists():
        fs.raw_verified = verified.read_text()
        for fid, (st, note) in parse_verified_md(fs.raw_verified).items():
            if fid in fs.facts:
                f = fs.facts[fid]
                f.verified = st
                if st in ("CONTRADICTED", "CONFLICT") or not f.note:
                    f.note = (note if not f.note else f"{f.note} | CHECK: {note}")[:700]
    if fixes and fixes.exists():
        fs.raw_fixes = fixes.read_text()
    for f in fs.facts.values():  # the facts file's own "Do not say" marks
        if re.match(r"\s*do not say\b", f.note, re.I) and f.status != "UNVERIFIED":
            f.status = "UNVERIFIED"
    return fs


def from_dossier(dossier) -> FactSheet:
    """The writers' room research (studio.schemas.creative.Dossier) as a fact sheet: contested claims are
    CONFLICT, claims with a verified data value PRIMARY, quoted ones PRESS, the rest SECONDARY."""
    fs = FactSheet()
    for c in dossier.claims:
        st = "CONFLICT" if c.contested else "PRIMARY" if getattr(c, "verified", None) else \
            "PRESS" if c.supporting_quote else "SECONDARY"
        fs.facts[c.id] = Fact(id=c.id, text=c.text, status=st, note=(c.supporting_quote or "")[:300],
                              quote=c.supporting_quote or "")
    fs.raw_facts = dossier.summary
    return fs


# ---------------------------------------------------------------- rule compiling (one cheap call, checkpointed)

RULES_SYSTEM = ("You turn a documentary's fact-check report into HARD RULES for its writers. You are strict and "
                "literal. Each rule says what the narration must not claim (or the only safe wording), and gives "
                "case-insensitive Python regexes that would catch the banned wordings in a sentence. Regexes must be "
                "specific enough not to catch the safe wording.")


def compile_rules(client, model: str, fs: FactSheet, agent: str = "material.rules") -> RuleList:
    prompt = f"""FACT-CHECK REPORT
{fs.raw_verified[:30000] or '(none)'}

PROPOSED FIXES
{fs.raw_fixes[:15000] or '(none)'}

DO-NOT-SAY LIST
{chr(10).join('- ' + d for d in fs.do_not_say) or '(none)'}

Write one rule per contradicted, conflicted or misleading claim above, and one per item of the do-not-say list
that is about wording (skip items that are just numbers already covered). Include scene details no source
supports (say what no source says). Ids H1, H2, ... For each, 0-3 regexes over a single spoken sentence (numbers
are spelled out in words in the narration, e.g. "twenty-one million"). Cite fact ids."""
    return client.call(agent=agent, model=model, schema=RuleList, system=RULES_SYSTEM, prompt=prompt, effort="low",
                       max_tokens=6000, reserve=0.02)


def check_rules(rl: RuleList) -> RuleList:
    """Drop regexes that don't compile or that match almost anything (a broken rule must not block a script)."""
    probe = "The man walked up to the counter and paid for a pass in nineteen eighty-seven."
    out = []
    for r in rl.rules:
        ok = []
        for p in r.forbidden:
            try:
                rx = re.compile(p, re.I)
            except re.error:
                continue
            if rx.search(probe) or len(p) < 4:
                continue
            ok.append(p)
        out.append(r.model_copy(update={"forbidden": ok}))
    return RuleList(rules=out)
