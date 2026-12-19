"""Inputs -> `Inputs`: the narration aligned to words.json, facts, evidence, the asset inventory and the diagram.

Two script shapes are read:
- a v4 directed script (`DirectedScriptV4` JSON: one object per sentence with VO, display, role, facts, spine cue,
  visual engine), the format the Story Engine writes and SCRIPT_AUDIT.md specifies;
- a script lab (`final.txt`, `final_display.txt`, `beats.md`, `facts.md`): ep01's format. Roles are inferred, the
  chapters and the diagram's state placement come from the beat sheet.

Nothing here decides a shot. It only turns files into typed facts the planner reasons over.
"""
from __future__ import annotations

import difflib
from collections import Counter
import hashlib
import json
import re
import subprocess
from pathlib import Path

from .model import (Asset, DiagramModel, ElementDef, Evidence, Fact, Inputs, Sentence, StateDef, Words)

_SENT = re.compile(r"(?<=[.?!])\s+|(?<=[.?!][\"”])\s+")


def norm(w: str) -> str:
    return re.sub(r"[^a-z0-9]", "", w.lower())


def alnum(s: str) -> str:
    return re.sub(r"[^a-z0-9]", "", s.lower())


def tokens(text: str) -> list[str]:
    """Script tokens as a voice aligner splits them: on spaces and hyphens ("twenty-eight" is two words)."""
    out = []
    for t in text.split():
        parts = [x for x in re.split(r"[-–]", t) if x]
        out += parts or [t]
    return out


def split_sentences(text: str) -> list[str]:
    return [x.strip() for x in _SENT.split(text.strip()) if x.strip()]


def load_words(path: Path | str) -> Words:
    d = json.loads(Path(path).read_text())
    if isinstance(d, dict):
        d = d.get("words", [])
    return [(w["word"], float(w["start"]), float(w["end"])) if isinstance(w, dict) else (str(w[0]), float(w[1]), float(w[2]))
            for w in d]


def align(tokens: list[str], words: Words) -> list[int | None]:
    """For each script token, the index of the spoken word it matches (difflib over normalised tokens; tokens the
    voice merged or split fall back to their neighbours)."""
    a = [norm(t) for t in tokens]
    b = [norm(w) for w, _, _ in words]
    sm = difflib.SequenceMatcher(None, a, b, autojunk=False)
    out: list[int | None] = [None] * len(a)
    for blk in sm.get_matching_blocks():
        for k in range(blk.size):
            out[blk.a + k] = blk.b + k
    # fill gaps by interpolation between known neighbours
    last = 0
    for i in range(len(out)):
        if out[i] is None:
            nxt = next((out[j] for j in range(i + 1, len(out)) if out[j] is not None), len(words) - 1)
            out[i] = min(max(last, 0), nxt)
        last = out[i]
    return out


# ---------------------------------------------------------------- roles

TURN_OPENERS = ("but ", "almost ", "and then", "so here", "united did", "it was a selling", "yes")


def infer_role(text: str, *, first_in_chapter: bool, first_in_para: bool, last_para: bool, chapter: int,
               prev_len: int) -> str:
    """A role for a sentence when the script does not carry one (script-lab format)."""
    t = text.lower().strip()
    n = len(t.split())
    if chapter == 1 and first_in_para and first_in_chapter:
        return "hook"
    if t.endswith("?"):
        return "hook" if chapter <= 1 else "turn"
    if '"' in text or "“" in text:
        return "evidence"
    if last_para:
        return "payoff" if not first_in_para else "callback"
    if n <= 5 and prev_len >= 8:
        return "reveal"
    if first_in_para and t.startswith(TURN_OPENERS):
        return "turn"
    if first_in_chapter:
        return "setup"
    return "explain"


# ---------------------------------------------------------------- script lab (ep01)

def parse_beats(md: str) -> tuple[list[tuple[str, str]], dict[str, list[str]]]:
    """Chapters [(first paragraph id, title)] and diagram state placement {state: [paragraph ids]} from a beat sheet."""
    chapters = []
    cur = None
    for line in md.splitlines():
        m = re.match(r"###\s+Chapter\s+\d+:\s*(.+?)\s*(\(|$)", line)
        if m:
            cur = re.sub(r"\s*\(.*$", "", m.group(1)).split(":")[0].strip()
            continue
        m = re.match(r"\*\*(P\d+)\*\*", line)
        if m and cur:
            chapters.append((m.group(1), cur))
            cur = None
    states: dict[str, list[str]] = {}
    for line in md.splitlines():
        m = re.match(r"\|\s*\*\*(S\d+)[^|]*\*\*\s*\|\s*([^|]+)\|", line)
        if m:
            paras = []
            for part in re.split(r"[/,]", m.group(2)):
                r = re.findall(r"P(\d+)", part)
                if len(r) == 2 and ("–" in part or "-" in part):
                    paras += [f"P{i:02d}" for i in range(int(r[0]), int(r[1]) + 1)]
                else:
                    paras += [f"P{int(x):02d}" for x in r]
            states[m.group(1)] = paras
    return chapters, states


def beat_facts(md: str) -> dict[str, list[str]]:
    """The fact ids (F01, F16a) a beat sheet cites under each paragraph's beat (**P10 (2:47-3:06)** ... up to the
    next paragraph or heading): {paragraph id: [fact ids]}. The Story Engine's facts name no paragraph; the beat
    sheet is where a lab episode ties a line to what it rests on."""
    out: dict[str, list[str]] = {}
    cur = None
    for line in md.splitlines():
        m = re.match(r"\*\*(P\d+)\b[^*]*\*\*", line)
        if m:
            cur = f"P{int(m.group(1)[1:]):02d}"
        elif line.startswith("#"):
            cur = None
        if cur:
            for f in re.findall(r"(?<![\w-])(F\d+[a-z]?)(?![\w-])", line):
                f = f"F{int(re.match(r'F(\d+)', f).group(1)):02d}" + re.sub(r"^F\d+", "", f)
                if f not in out.setdefault(cur, []):
                    out[cur].append(f)
    return out


def _src_quotes(src: str) -> tuple[list[str], dict[str, str]]:
    """The document passages a fact's source note quotes, and the document named just before each."""
    quotes, docs = [], {}
    for m in re.finditer(r"\"([^\"]*)\"", src):
        q = m.group(1).strip()
        before = src[max(0, m.start() - 40):m.start()]
        if re.search(r"narration|script", before, re.I) or re.search(r"\bnot\s*$|\bnever\s*$", before, re.I):
            continue   # the narration's wording, or a phrase the note says NOT to use
        quotes.append(q)
        doc = re.search(r"((?:FY\d{4} |Q\d \d{4} )?(?:10-K|10-Q|8-K|S-1|annual report|earnings release)"
                        r"(?: \d{4}-\d{2}-\d{2})?)\s*:[^:;]*$", before, re.I)
        if doc:
            docs[q] = doc.group(1)
    return quotes, docs


def _keep_quotes(quotes: list[str]) -> list[str]:
    """Passages fit to set as a document: long enough to read as one, and free of OCR misreads ('how le would')."""
    from ..editorial.ocr import garbles
    from ..editorial.table_text import table_like
    return list(dict.fromkeys(q for q in quotes if len(q) >= 18 and len(q.split()) >= 3 and "**" not in q
                              and not garbles(q) and not table_like(q)))


def _story_facts(md: str) -> tuple[list[Fact], dict[str, str]]:
    """The Story Engine's facts: a FactBase JSON ({"facts": [{id, fact, status, source, quote, ...}]}) or a facts.md
    of F-rows (| F01 | claim | status | source |) with a source-key table (| S-LAT | source | url |). They name no
    paragraph (the script cites fact ids, not P rows), so `para` is empty: a quote the narration reads or
    paraphrases still finds its evidence; a passage is not tied to a paragraph."""
    keys: dict[str, str] = {}
    facts: list[Fact] = []
    if md.lstrip().startswith("{"):
        data = json.loads(md)
        for f in data.get("facts") or []:
            q = (f.get("quote") or "").strip().strip('"')
            facts.append(Fact(id=str(f.get("id", "")), para="", claim=f.get("fact", ""), status=str(f.get("status", "")),
                              source=f.get("source_url") or f.get("source") or "", quotes=_keep_quotes([q] if q else []),
                              source_key=f.get("source", "") or ""))
            if f.get("source"):
                keys.setdefault(f["source"], f.get("source") or "")
        return facts, keys
    from ..story.facts import ROW
    for line in md.splitlines():
        cells = [c.strip() for c in line.strip().strip("|").split("|")]
        if len(cells) >= 2 and re.fullmatch(r"S-[A-Z0-9-]+", cells[0]):
            # the credit: the publication in italics (*Los Angeles Times*), else the source up to its first comma
            pub = re.search(r"\*([^*]{3,60})\*", cells[1])
            keys[cells[0]] = (pub.group(1) if pub else re.split(r",\s", re.sub(r"[*_]", "", cells[1]))[0]).strip()
    for line in md.splitlines():
        if not ROW.match(line):
            continue
        cells = [c.strip() for c in line.strip().strip("|").split("|")]
        claim = re.sub(r"\*\*", "", cells[1]) if len(cells) > 1 else ""
        status = cells[2] if len(cells) > 2 else ""
        src = cells[3] if len(cells) > 3 else ""
        quotes, docs = _src_quotes(src)
        key = next((k for k in keys if re.search(rf"(?<![\w-]){re.escape(k)}(?![\w-])", src)), "")
        facts.append(Fact(id=cells[0], para="", claim=claim, status=status, source=src, quotes=_keep_quotes(quotes),
                          source_key=key, quote_docs=docs))
    return facts, keys


def table_like(q: str) -> bool:
    """A table's cells, not a passage ("Net cash flow ~$330 ~$590 ~80%", ep01 fact 06): never a document quote."""
    from ..editorial.table_text import table_like as tl
    return tl(q)


def parse_facts(md: str) -> tuple[list[Fact], dict[str, str]]:
    """Rows of a facts table (| P | claim | status | source |) and the source-key legend (**PRES**: ...); else the
    Story Engine's facts (F-rows or FactBase JSON, `_story_facts`)."""
    if md.lstrip().startswith("{"):
        return _story_facts(md)
    keys = {}
    for m in re.finditer(r"^- \*\*([A-Z0-9]+)\*\*:\s*(.+)$", md, re.M):
        keys[m.group(1)] = m.group(2).strip()
    facts = []
    n = 0
    for line in md.splitlines():
        cells = [c.strip() for c in line.strip().strip("|").split("|")]
        if len(cells) < 4 or not re.fullmatch(r"\d{1,2}", cells[0]):
            continue
        n += 1
        para = f"P{int(cells[0]):02d}"
        src = cells[3]
        # pair quotes left to right (short ones included, so a closing mark never opens the next quote); a quote
        # the note says is the NARRATION's wording is not a document passage
        quotes, docs = [], {}
        for m in re.finditer(r"\"([^\"]*)\"", src):
            q = m.group(1).strip()
            before = src[max(0, m.start() - 40):m.start()]
            if re.search(r"narration|script", before, re.I) or re.search(r"\bnot\s*$|\bnever\s*$", before, re.I):
                continue   # the narration's wording, or a phrase the note says NOT to use
            quotes.append(q)
            doc = re.search(r"((?:FY\d{4} |Q\d \d{4} )?(?:10-K|10-Q|8-K|S-1|annual report|earnings release)"
                            r"(?: \d{4}-\d{2}-\d{2})?)\s*:[^:;]*$", before, re.I)
            if doc:
                docs[q] = doc.group(1)
        if "quote" in cells[2].lower():
            quotes += [m.group(1).strip() for m in re.finditer(r"\"([^\"]*)\"", cells[1])]
        quotes = [q for q in quotes if len(q) >= 18 and len(q.split()) >= 3 and "**" not in q and not table_like(q)]
        key = next((k for k in keys if re.search(rf"\b{k}\b", src)), "")
        facts.append(Fact(id=f"{para}.f{n}", para=para, claim=cells[1], status=cells[2], source=src,
                          quotes=list(dict.fromkeys(quotes)), source_key=key, quote_docs=docs))
    if not facts:
        return _story_facts(md)
    return facts, keys


def lab_sentences(final: str, display: str, words: Words, chapters: list[tuple[str, str]], facts: list[Fact],
                  spine_paras: dict[str, list[str]] | None = None,
                  para_facts: dict[str, list[str]] | None = None) -> list[Sentence]:
    paras = [p.strip() for p in final.strip().split("\n\n") if p.strip()]
    dparas = [p.strip() for p in display.strip().split("\n\n") if p.strip()]
    if len(paras) != len(dparas):
        raise ValueError(f"final.txt has {len(paras)} paragraphs, final_display.txt {len(dparas)}")
    toks, owner = [], []
    sents: list[tuple[int, str, str]] = []
    for pi, (p, dp) in enumerate(zip(paras, dparas)):
        ss, ds = split_sentences(p), split_sentences(dp)
        if len(ss) != len(ds):
            ds = ss  # display out of step: fall back to the spoken form
        for s, d in zip(ss, ds):
            k = len(sents)
            sents.append((pi, s, d))
            for t in tokens(s):
                toks.append(t)
                owner.append(k)
    idx = align(toks, words)
    first_tok: dict[int, int] = {}
    last_tok: dict[int, int] = {}
    for ti, k in enumerate(owner):
        first_tok.setdefault(k, idx[ti])
        last_tok[k] = idx[ti]
    chap_of_para = {}
    ci, title = 0, ""
    starts = {p: t for p, t in chapters}
    for pi in range(len(paras)):
        pid = f"P{pi + 1:02d}"
        if pid in starts:
            ci += 1
            title = starts[pid]
        chap_of_para[pid] = (max(ci, 1), title or "")
    out: list[Sentence] = []
    count: dict[int, int] = {}
    for k, (pi, s, d) in enumerate(sents):
        pid = f"P{pi + 1:02d}"
        count[pi] = count.get(pi, 0) + 1
        i0 = first_tok[k]
        i1 = max(i0 + 1, last_tok[k] + 1)
        ch, ct = chap_of_para[pid]
        first_ch = count[pi] == 1 and pid in starts
        role = infer_role(s, first_in_chapter=first_ch, first_in_para=count[pi] == 1,
                          last_para=pi == len(paras) - 1, chapter=ch,
                          prev_len=len(out[-1].text.split()) if out else 0)
        fids = [f.id for f in facts if f.para == pid and _overlap(f.claim, s) >= 0.3]
        fids += [f for f in _cited_here(pid, k, sents, facts, para_facts or {}) if f not in fids]
        out.append(Sentence(id=f"{pid}.s{count[pi]}", para=pid, chapter=ch, chapter_title=ct, text=s, display=d,
                            i0=i0, i1=i1, t0=words[i0][1], t1=words[i1 - 1][2], role=role, facts=fids))
    return out


CITE_OVERLAP = 0.15


def _cited_here(pid: str, k: int, sents: list[tuple[int, str, str]], facts: list[Fact],
                para_facts: dict[str, list[str]]) -> list[str]:
    """The beat sheet's facts for paragraph `pid` that sentence k rests on: each cited fact goes to the paragraph's
    sentences that share the most of its words (at least CITE_OVERLAP of the claim), and to every sentence of the
    paragraph when none does (the beat cites it for the paragraph as a whole)."""
    by_id = {f.id: f for f in facts}
    pi = int(pid[1:]) - 1
    mine = [j for j, (q, _, _) in enumerate(sents) if q == pi]
    out = []
    for fid in para_facts.get(pid, []):
        f = by_id.get(fid)
        if f is None:
            continue
        ov = {j: max(_overlap(f.claim, sents[j][1]), _overlap(f.claim, sents[j][2])) for j in mine}
        top = max(ov.values(), default=0.0)
        if top < CITE_OVERLAP or ov.get(k, 0.0) >= top - 0.05:
            out.append(fid)
    # a fact the beat sheet does not cite still backs the sentence that writes its figure in its words: the same
    # number (1981, 233,509.93, 19%) and a fifth of the claim's words
    nums = _numbers(sents[k][2])
    if nums:
        for f in facts:
            if f.para or f.id in out:
                continue
            shared = nums & _numbers(f.claim)
            ov = max(_overlap(f.claim, sents[k][1]), _overlap(f.claim, sents[k][2]))
            # a year alone is shared by much that happened in it: it takes twice the words
            if shared and ov >= (0.4 if all(re.fullmatch(r"1[6-9]\d\d|20\d\d", n) for n in shared) else 0.2):
                out.append(f.id)
    return out


def _numbers(s: str) -> set[str]:
    """The figures a text writes in digits, as bare digit strings ("$233,509.93" -> "233509.93"); one-digit counts
    are left out (they match anything)."""
    return {n.replace(",", "") for n in re.findall(r"\d[\d,]*(?:\.\d+)?", s) if len(n.replace(",", "")) >= 2}


def _content(s: str) -> set[str]:
    stop = {"the", "a", "an", "of", "and", "to", "in", "on", "it", "its", "was", "is", "that", "for", "by", "with",
            "at", "as", "be", "had", "has", "from", "this", "they", "their", "you", "your"}
    return {norm(w)[:6] for w in s.split() if norm(w) and norm(w) not in stop}


def _overlap(a: str, b: str) -> float:
    x, y = _content(a), _content(b)
    return len(x & y) / max(1, len(x))


# ---------------------------------------------------------------- directed script (v4)

_SEQ_ID = re.compile(r"^[A-Z]{1,3}\d{1,3}$")
CHAPTER_NAME_MAX = 30


def chapter_name(seq: str, titles: dict[str, str] | None = None) -> str:
    """The on-screen name of a directed script's sequence: its architecture title ('Fridays in Bayonne'), else the
    sequence key itself only when it reads as a name. A bare internal id ('Q3') is never a chapter name: it reached
    every card's kicker, pill and the chapter chip as "Q3" (salad_back), which tells a viewer nothing."""
    t = ((titles or {}).get(seq) or "").strip()
    if not t:
        t = "" if _SEQ_ID.match(seq.strip()) else seq.strip()
    if len(t) > CHAPTER_NAME_MAX:   # the chapter chip holds 32 characters (StageChapter.label); never an ellipsis
        head = re.split(r"\s*[,;:\u2014]\s*", t)[0]
        t = head if len(head) <= CHAPTER_NAME_MAX else t[:CHAPTER_NAME_MAX + 1].rsplit(" ", 1)[0].rstrip(" ,;:-")
    return t


def sequence_titles(architecture: dict | None) -> dict[str, str]:
    """{sequence id: title} from a v4 architecture.json (the file beside directed_script.json)."""
    out = {}
    for q in (architecture or {}).get("sequences") or []:
        if isinstance(q, dict) and q.get("id") and q.get("title"):
            out[str(q["id"])] = str(q["title"])
    return out


def directed_sentences(directed: dict, words: Words,
                       titles: dict[str, str] | None = None) -> tuple[list[Sentence], list[tuple[str, str]]]:
    """Sentences of a DirectedScriptV4 (dict), re-timed to the voice's words (the script's t_start/t_end are
    estimates; words.json is the truth). Chapters are the script's sequences, named by `titles` (the
    architecture's sequence titles); an untitled sequence id is not shown (chapter_name)."""
    ss = directed["sentences"]
    toks, owner = [], []
    for k, s in enumerate(ss):
        for t in tokens(s["vo"]):
            toks.append(t)
            owner.append(k)
    idx = align(toks, words)
    first_tok: dict[int, int] = {}
    last_tok: dict[int, int] = {}
    for ti, k in enumerate(owner):
        first_tok.setdefault(k, idx[ti])
        last_tok[k] = idx[ti]
    out, chapters, seen = [], [], {}
    for k, s in enumerate(ss):
        seq = s.get("sequence") or "Q1"
        name = chapter_name(seq, titles)
        if seq not in seen:
            seen[seq] = len(seen) + 1
            chapters.append((s.get("beat") or seq, name))
        i0 = first_tok.get(k, 0)
        i1 = max(i0 + 1, last_tok.get(k, i0) + 1)
        vis = s.get("visual") or {}
        out.append(Sentence(id=s.get("id") or f"x{k}", para=s.get("beat") or seq, chapter=seen[seq], chapter_title=name,
                            text=s["vo"], display=s.get("display") or s["vo"], i0=i0, i1=i1, t0=words[i0][1],
                            t1=words[i1 - 1][2], role=s.get("role") or "explain", facts=list(s.get("facts") or []),
                            spine_cue=s.get("spine_cue") or ((vis.get("spine") or {}).get("to") or ""),
                            spine_word=s.get("spine_word") or ((vis.get("spine") or {}).get("on_word") or ""),
                            engine=vis.get("engine") or "", scene=bool(s.get("scene"))))
    return out, chapters


# ---------------------------------------------------------------- evidence

def _credit_for_file(file: str, sources: dict) -> str:
    ev = (sources or {}).get("evidence") or {}
    m = re.search(r"slide0*(\d+)", file)
    if m:
        n = m.group(1)
        for v in ev.values():
            if re.search(rf"slide {n}\b", v.get("credit", "")):
                return v["credit"]
        for v in ev.values():
            if "presentation" in v.get("credit", "").lower():
                return re.sub(r"slide \d+", f"slide {n}", v["credit"])
    for v in ev.values():
        if v.get("url", "").endswith(file):
            return v["credit"]
    head = re.split(r"[_.\-]", file.lower())[0]
    for k in sorted(ev):
        if head and k.lower().split("_")[0] == head:
            return ev[k]["credit"]
    return file


def short_label(credit: str) -> str:
    m = re.search(r"slide (\d+)", credit, re.I)
    if m:
        return f"Slide {m.group(1)}"
    if "presentation" in credit.lower():
        return "Investor presentation"
    if "earnings release" in credit.lower():
        q = re.search(r"Q\d \d{4}", credit)
        return f"{q.group(0)} earnings release" if q else "Earnings release"
    m = re.search(r"Form ([0-9A-Z-]+)", credit)
    if m:
        return f"Form {m.group(1)}"
    m = re.search(r"\b(?:([A-Z][a-z]+) )?(\d+-[KQ])\b", credit)
    if m:
        return f"{m.group(1) + ' ' if m.group(1) and m.group(1) != 'Form' else 'Form '}{m.group(2)}"
    if credit.strip().lower().endswith("filing"):
        return "The filing"
    return _source_name(credit)


LABEL_MAX = 28   # DocQuoteProps.doc_label


def _source_name(credit: str) -> str:
    """A press, court or book credit as a source line can show it. The old fallback, the credit's first three words,
    put "The New Yorker," "Seligson v. New", "In Re Ira" and "SETTLEMENTS SET IN" on salad_back's cards."""
    c = re.sub(r"\s+", " ", credit.replace("\u2010", "-")).strip()
    # 'Headline - The New York Times': the publication
    m = re.match(r"^.+?\s[-\u2013\u2014]\s(.+)$", c)
    if m and len(m.group(1)) <= LABEL_MAX:
        c = m.group(1)
    # 'The New Yorker, 1964-11-14' -> 'The New Yorker, 1964'
    c = re.sub(r",\s*(\d{4})-\d{2}-\d{2}\b", r", \1", c)
    # a case: its name before the reporter cite ('Seligson v. New York Produce Exchange, 378 F. Supp. 1076')
    if re.search(r"\bv\.\s|^In [Rr]e\b", c):
        c = c.split(",")[0]
        c = re.sub(r"\s*(?:&\s*)?\b(?:Co\.|Company|Inc\.?|Corp\.?|Corporation)$", "", c)
        if len(c) > LABEL_MAX and " v. " in c:
            c = c.split(" v. ")[0] + " ruling"      # 'Seligson v. New York Produce Exchange' -> 'Seligson ruling'
    if len(c) > LABEL_MAX and ":" in c:
        c = c.split(":")[0]                      # a book's title before its subtitle
    if len(c) > LABEL_MAX:
        from .moves import _clip
        c = _clip(c, LABEL_MAX)
    c = c.strip(" ,;:-")
    if c.isupper() and len(c) > 6:               # a headline in capitals reads as a shout on a source line
        c = c.title()
    return c


def screen_credit(credit: str) -> str:
    """A one-line on-screen source: drop the exhibit parentheses and 'Holdings'."""
    c = re.sub(r"\s*\(.*?\)", "", credit).replace(" Holdings", "")
    return re.sub(r",\s*filed\s+", " · ", c).replace(", ", " · ")[:80]


def _joins(p: str, k: str) -> bool:
    """A capture's (OCR'd, run-together) phrase belongs to a passage: most of one is inside the other."""
    if not p or not k:
        return False
    if p in k or k in p:
        return True
    m = difflib.SequenceMatcher(None, p, k, autojunk=False).find_longest_match(0, len(p), 0, len(k))
    return m.size >= 0.7 * min(len(p), len(k)) and m.size >= 16


def _doc_credit(doc: str, company: str) -> str:
    """'FY2019 10-K' -> 'United Airlines Holdings, Form 10-K for FY2019'; '8-K 2020-06-26' -> '..., Form 8-K, 2020-06-26'."""
    m = re.match(r"(?:(FY\d{4}|Q\d \d{4}) )?(10-K|10-Q|8-K|S-1)(?: (\d{4}-\d{2}-\d{2}))?", doc, re.I)
    who = f"{company}, " if company else ""
    if m:
        out = f"{who}Form {m.group(2).upper()}"
        if m.group(1):
            out += f" for {m.group(1)}"
        if m.group(3):
            out += f", {m.group(3)}"
        return out
    return f"{who}{doc}"


def build_evidence(facts: list[Fact], keys: dict[str, str], captures: Path | None, sources: dict | None,
                   narration: str = "", company: str = "") -> list[Evidence]:
    """Evidence passages from the facts' verbatim quotes, joined to the evidence stage's page captures
    (`<key>.cap.json`: image, rects, phrases, file) by whitespace-free matching (captures of slides carry OCR'd,
    run-together phrases; the clean text comes from the facts)."""
    out: dict[str, Evidence] = {}
    for f in facts:
        said = alnum(narration)
        for q in f.quotes:
            k = alnum(q)
            if len(k) < 16 or table_like(q):
                continue    # too short to read as a passage, or a table's cells ("Net cash flow ~$330 ~$590")
            if said and k in said and "quote" not in f.status.lower():
                continue  # the narration's own words, quoted in a note
            if k in out:
                out[k].facts.append(f.id)
                out[k].paras.append(f.para)
                continue
            legend = keys.get(f.source_key, f.source_key)
            credit = re.split(r"\s*\(", legend)[0] if legend else ""
            if f.quote_docs.get(q):
                credit = _doc_credit(f.quote_docs[q], company)
            credit = credit or (f"{company}, filing" if company else "the filing")
            out[k] = Evidence(id=f"ev{len(out) + 1:02d}", quote=q.replace("...", "…"), credit=credit,
                              label=short_label(credit), facts=[f.id], paras=[f.para])
    caps = sorted(Path(captures).glob("*.cap.json")) if captures and Path(captures).is_dir() else []
    for cj in caps:
        meta = json.loads(cj.read_text())
        name = cj.name.split(".")[0]
        phr = [alnum(p) for p in meta.get("phrases") or []]
        credit = _credit_for_file(meta.get("file", ""), sources or {})
        hit = None
        for k, ev in out.items():
            if any(_joins(p, k) for p in phr):
                hit = ev
                break
        clean = [p for p in meta.get("phrases") or [] if " " in p and max(len(t) for t in p.split()) < 24]
        if hit is None and clean:
            q = clean[0]
            hit = Evidence(id=f"ev{len(out) + 1:02d}", quote=q, credit=credit, label=short_label(credit))
            out[alnum(q)] = hit
        if hit is None:
            continue
        if hit.capture is None:
            hit.capture = Path(meta["image"])
            hit.rects = meta.get("rects") or []
            hit.credit = credit if credit != meta.get("file") else hit.credit
            hit.label = short_label(hit.credit)
            page = cj.parent / "pages" / f"{name}_page.png"
            pj = cj.parent / "pages" / f"{name}_page.json"
            if page.exists() and pj.exists():
                pm = json.loads(pj.read_text())
                hit.page, hit.page_rects = page, pm.get("rects") or []
    return list(out.values())


# ---------------------------------------------------------------- assets

def _person_names(text: str) -> list[str]:
    return re.findall(r"\b([A-Z][a-z]+(?:\s+[A-Z][a-z]+)+)\b", text)


def _year(d: str | int | None) -> int | None:
    if isinstance(d, int):
        return d
    m = re.search(r"\b(1[89]\d\d|20\d\d)\b", str(d or ""))
    return int(m.group(1)) if m else None


def _credit(author: str, licence: str) -> str:
    who = re.sub(r"\s*\(.*?\)\s*", " ", (author or "").split("|")[0].split("\n")[0]).strip()
    if licence.lower().startswith("no known restrictions"):
        return "Library of Congress" if "Library of Congress" in who or not who else f"{who} / Library of Congress"
    if licence.lower() == "public domain":
        return f"{who} / public domain" if who else "public domain"
    return f"{who} / {licence}" if who else licence


def video_windows(path: Path, duration: float, *, length: float = 7.0, min_gap: float = 10.0, cache_dir: Path | None = None
                  ) -> list[tuple[float, float]]:
    """Distinct shots inside a clip: 1 fps signatures (32x18 grey), then windows >= min_gap apart whose
    signatures differ, so a long clip can serve two different lines without repeating a picture."""
    key = hashlib.sha1(f"{path}:{path.stat().st_size}:{length}:{min_gap}:v1".encode()).hexdigest()[:16]
    cf = (cache_dir / f"windows-{key}.json") if cache_dir else None
    if cf and cf.exists():
        return [tuple(x) for x in json.loads(cf.read_text())]
    import numpy as np
    try:
        raw = subprocess.run(["ffmpeg", "-v", "error", "-i", str(path), "-vf", "fps=1,scale=32:18,format=gray", "-f", "rawvideo",
                              "-"], capture_output=True, check=True, timeout=120).stdout
        sig = np.frombuffer(raw, np.uint8).reshape(-1, 18, 32).astype(np.float32)
    except Exception:  # noqa: BLE001 - no ffmpeg / unreadable: one window from the middle
        return [(max(0.0, duration / 2 - length / 2), min(length, duration))]
    n = len(sig)
    out: list[tuple[float, float]] = []
    t = 1.0
    while t + length <= min(duration, n) - 0.5:
        a = sig[int(t):int(t + length)].mean(axis=0)
        if all(abs(t - o) >= min_gap and float(np.abs(a - sig[int(o):int(o + length)].mean(axis=0)).mean()) > 6.0
               for o, _ in out):
            out.append((round(t, 1), length))
        t += 2.0
    if not out:
        out = [(max(0.0, duration / 2 - length / 2), min(length, duration))]
    if cf:
        cf.parent.mkdir(parents=True, exist_ok=True)
        cf.write_text(json.dumps(out))
    return out


def load_manifest(path: Path, *, cache_dir: Path | None = None) -> list[Asset]:
    """A real-picture manifest: the hand/sourcing format (`id`, `shows`, `licence`) or the real_library stage's
    (`file`, `title`, `license`, `suggested_use`). Rows with `kind: plate` are house illustration plates (the plates
    stage's manifest is sourcing's plus its plates): assets of kind "plate", never photos."""
    root = Path(path).parent
    out = []
    for m in json.loads(Path(path).read_text()):
        f = root / m["file"]
        if not f.exists():
            continue
        if m.get("kind") == "plate":  # a house illustration plate the plates stage drew (studio/plates)
            pid = m.get("id") or f"plate:{f.stem}"
            out.append(Asset(id=pid if pid.startswith("plate:") else f"plate:{pid}", kind="plate", file=f,
                             text=" ".join(str(m.get(k) or "") for k in ("shows", "why", "lines")).strip(),
                             credit=m.get("credit") or "Illustration: Line Item", licence=m.get("license") or "",
                             width=int((m.get("resolution") or [0, 0])[0] or 0),
                             height=int((m.get("resolution") or [0, 0])[1] or 0),
                             meta={**m, "scene": m.get("shows") or ""}))
            continue
        aid = m.get("id") or Path(m["file"]).stem
        is_video = f.suffix.lower() in (".mp4", ".mov", ".webm")
        text = " ".join(str(m.get(k) or "") for k in ("shows", "title", "notes", "phrase", "brief", "why"))
        text += " " + " ".join(m.get("tags") or [])
        licence = m.get("licence") or m.get("license") or ""
        use = m.get("suggested_use") or ""
        if use == "texture":
            # period/place texture (studio/sourcing/texture.py): matched and captioned by its generic subject only,
            # so the archive's own names (another firm, another town) never stand in for the story's
            text = " ".join([str(m.get("shows") or "")] + [str(t) for t in m.get("texture_terms") or []])
        portrait = (not is_video) and (use == "portrait" or "portrait" in (m.get("shows") or "").lower()
                                       or aid.startswith(("exec_", "portrait")))
        year = _year(m.get("year") or m.get("date"))
        a = Asset(id=aid, kind="video" if is_video else ("portrait" if portrait else "photo"), file=f, text=text.strip(),
                  credit=_credit(m.get("author") or "", licence), year=year, date=str(m.get("date") or ""),
                  licence=licence, width=int(m.get("width") or (m.get("resolution") or [0, 0])[0] or 0),
                  height=int(m.get("height") or (m.get("resolution") or [0, 0])[1] or 0),
                  duration=float(m.get("duration") or 0.0),
                  people=_person_names(m.get("shows") or m.get("title") or "") if portrait else [],
                  archive=bool(year and year < 1975), meta=m)
        if is_video:
            a.windows = video_windows(f, a.duration or 30.0, cache_dir=cache_dir)
        out.append(a)
    return out


def load_plates(plates_dir: Path) -> list[Asset]:
    """House illustration plates: `<name>.jpg` with the scene each was generated from (cost_log.jsonl)."""
    d = Path(plates_dir)
    if not d.is_dir():
        return []
    scenes = {}
    log = d / "cost_log.jsonl"
    if log.exists():
        for line in log.read_text().splitlines():
            try:
                r = json.loads(line)
            except ValueError:
                continue
            scenes[r.get("name")] = r.get("scene") or ""
    out = []
    for f in sorted(d.glob("*.jpg")):
        if f.stem.startswith(("sheet", "take")) or f.stem not in scenes:
            continue
        out.append(Asset(id=f"plate:{f.stem}", kind="plate", file=f, text=f"{f.stem.replace('_', ' ')} {scenes[f.stem]}",
                         credit="Illustration: Line Item", meta={"scene": scenes[f.stem]}))
    return out


# ---------------------------------------------------------------- the diagram

# The Money Pipe component's vocabulary (renderer/src/kit/stage/MoneyPipe.tsx, docs/STAGE.md): which words name
# which element, where the camera frames it and which part a state may hold back. This is the component's
# contract, like a DiagramSpec's element labels; it carries no episode decisions.
MONEY_PIPE_ELEMENTS = {
    "card": ElementDef("card", ["swipe", "credit card", "card", "cards"], "card", "card", "cards"),
    "partner": ElementDef("partner", ["chase", "partner", "partners", "bank behind"], "inlets", "partner", "partner"),
    "flights": ElementDef("flights", ["flying", "flights", "miles earned"], "inlets", "flights", "flights"),
    "reservoir": ElementDef("reservoir", ["the program", "mileageplus", "reservoir", "net cash flow"], "reservoir",
                            "reservoir", "level"),
    "seal": ElementDef("seal", ["the airline"], "seal", "seal"),
    "outlet": ElementDef("outlet", ["award seats", "award trips", "cashing miles", "flowing the other way"],
                         "reservoir", "outlet", "outlet"),
    "box": ElementDef("box", ["cayman", "caymans", "brand-new company", "vault", "valuables"], "box", "box", "box"),
    "valve": ElementDef("valve", ["swept", "every day", "rent", "daily"], "valve", "valve", "valve"),
    "ledger": ElementDef("ledger", ["lenders", "the till", "their cut"], "ledger", "ledger", "ledger"),
    "ownership": ElementDef("ownership", ["united did", "owned the company"], "all", "ownership", "ownership"),
    "thread": ElementDef("thread", ["tripwire", "default"], "exits", "thread", "thread"),
    "door": ElementDef("door", ["new loyalty program", "on the side"], "exits", "door", "door"),
    "dial": ElementDef("dial", ["full discretion", "lever", "levers", "what your miles can buy", "control redemption"],
                       "dial", "dial", "dial"),
    "gauge": ElementDef("gauge", ["owed", "an iou", "a debt", "balance sheet", "unspent miles"], "gauge", "gauge", "gauge"),
    "counter": ElementDef("counter", ["twenty-six billion", "three companies"], None, "counter"),
    "exit:0": ElementDef("exit:0", ["worth less"], "exits", None, None, "exits"),
    "exit:1": ElementDef("exit:1", ["move the money"], "exits", None, None, "exits"),
    "exit:2": ElementDef("exit:2", ["shut the program down", "shutting mileageplus down"], "exits", None, None, "exits"),
    "exit:3": ElementDef("exit:3", ["goes bankrupt", "bankruptcy"], "exits", None, None, "exits"),
}
MONEY_PIPE_STATES = [
    StateDef("S1", "the machine: a swipe pays the partner, which buys miles from the program, which pays the airline",
             ["card", "partner", "reservoir", "seal", "outlet"], ["follow", "buys", "pays", "use it"], accent="card"),
    StateDef("S2", "the pandemic: flights a trickle, partner halved, award seats flow back, the reservoir rises",
             ["flights", "partner", "outlet"], ["slowed", "fell", "flowing the other way", "pay the program back"],
             accent="outlet", deferrable=["outlet"]),
    StateDef("S3", "the vault: the program's valuables lift into an offshore box", ["box"],
             ["went into", "moving", "built like"], accent="box"),
    StateDef("S4", "rent and sweep: a daily valve diverts every dollar to the lenders first; the box is owned by United",
             ["valve", "ledger", "ownership"], ["rent", "swept", "took their cut"], accent="valve",
             deferrable=["ownership"]),
    StateDef("S5", "the tripwire: shutting down is a default; any new program is chained to the same lenders",
             ["thread", "door"], ["counted as", "pledged"], accent="thread"),
    StateDef("S6", "the loose part: the full-discretion dial on what miles buy; the member card appears twice",
             ["dial", "card"], ["change", "discretion", "lever", "almost everything"], accent="dial",
             deferrable=["cards"]),
    StateDef("S7", "copies: three airlines, three boxes, a counter", ["counter"], ["took the hint", "borrowed"],
             accent="counter"),
    StateDef("S8", "repaid: the ledger leaves, the box goes grey", ["ledger"], ["paid", "repaid", "went home"],
             accent="box", deferrable=["ledger_gone"]),
    StateDef("S9", "what's left: the owed-to-members gauge", ["gauge"], ["owe", "owed", "an iou", "are"], accent="gauge"),
]
MONEY_PIPE_REST = {"S1": "machine", "S2": "machine"}


def money_pipe_model(placement: dict[str, list[str]] | None = None) -> DiagramModel:
    states = [StateDef(**{**s.__dict__, "paras": list((placement or {}).get(s.id, []))}) for s in MONEY_PIPE_STATES]
    return DiagramModel(component="money_pipe", name="the Money Pipe", states=states,
                        elements=dict(MONEY_PIPE_ELEMENTS), rest_focus=dict(MONEY_PIPE_REST))


ACTOR_KINDS = ("token", "container", "counter", "gauge")
CLOSEUP_GAIN = 1.3   # a close-up must zoom this much past the state's own camera, or it is not a punch-in


def actor_closeups(spec: dict) -> tuple[dict, dict[str, dict[str, str]], dict[str, tuple[str, ...]]]:
    """Per-state close-ups on the diagram's actors, so a line that names one can punch in on it. A close-up is the
    actor's box widened until no word is cut (diagram_layout.auto_focus); in a dense drawing that widening often gives
    back the whole frame, so one is kept only where it zooms CLOSEUP_GAIN past the state's resting camera (else the
    actor is spotlit instead: moves.diagram_candidates). Actors move between states, so each close-up belongs to a
    state; equal ones share a name. A spotlight's cut-in on one actor, or on two lit together, rides along as a
    spot_/spotn_ focus (diagram_layout.spot_foci; the renderer takes it when it lights them on the resting camera).
    Returns the spec with the close-ups and cut-ins added to its foci (numbers, which compile_spec passes through),
    {element: {state: focus name}} and {element: the states whose drawing holds it}."""
    try:
        from itertools import combinations

        from studio.schemas.diagram import DiagramSpec
        from studio.schemas.diagram_layout import (auto_focus, camera_intruders, camera_of, compile_spec, layout,
                                                   spot_foci, spot_parse)
        model = DiagramSpec.model_validate(spec)
        compiled = compile_spec(model)
    except Exception:  # noqa: BLE001 - a spec the renderer rejects gets no close-ups; validate_props says why
        return spec, {}, {}
    foci = dict(spec.get("foci") or {})
    out: dict[str, dict[str, str]] = {}
    shown: dict[str, list[str]] = {}
    for st, cst in zip(model.states, compiled.states, strict=True):
        placed = layout(model, st.name)
        for i in placed:
            shown.setdefault(i, []).append(st.name)
        rest_zoom = camera_of(compiled, cst)[1][2]
        for e in model.elements:
            if e.kind not in ACTOR_KINDS or e.id not in placed:
                continue
            f = [round(v, 1) for v in auto_focus(placed, [e.id], 80, 2.0)]
            if f[2] < rest_zoom * CLOSEUP_GAIN or camera_intruders(placed, f):
                continue  # no gain, or no widening keeps the drawing whole and clear of the captions: spotlight it
            name = next((k for k, v in foci.items() if k.startswith(f"el_{e.id}") and isinstance(v, list)
                         and all(abs(a - b) < 1 for a, b in zip(v, f))), None)
            if name is None:
                name = f"el_{e.id}_{st.name.lower()}"
                foci[name] = f
            out.setdefault(e.id, {})[st.name] = name
        actors = [e.id for e in model.elements if e.kind in ACTOR_KINDS and e.id in placed]
        spots = spot_foci(compiled, st.name, [(a,) for a in actors] + list(combinations(actors, 2)))
        # a cut-in is derived: one computed now replaces a stale one under the same key (whose fades may differ)
        fresh = {spot_parse(k)[0] for k in spots}
        foci = {k: v for k, v in foci.items() if spot_parse(k)[0] not in fresh or k in spots}
        foci.update(spots)
    changed = foci != dict(spec.get("foci") or {})
    return ({**spec, "foci": foci} if changed else spec), out, {k: tuple(v) for k, v in shown.items()}


DEFERRABLE_KINDS = ("stamp", "counter")
# a verdict stamp's word as narration says it ("she sided with American" is the UPHELD stamp)
VERDICT_SAID = {"upheld": ["sided with", "ruled for", "ruled in favor", "upheld"],
                "dismissed": ["dismissed", "threw out"], "overturned": ["overturned", "reversed"]}
_ONES = "zero one two three four five six seven eight nine ten eleven twelve thirteen fourteen fifteen sixteen " \
        "seventeen eighteen nineteen".split()
_TENS = "_ _ twenty thirty forty fifty sixty seventy eighty ninety".split()


def _two_digits(n: int) -> str:
    return _ONES[n] if n < 20 else _TENS[n // 10] + ("" if n % 10 == 0 else " " + _ONES[n % 10])


def said_year(y: int) -> list[str]:
    """How a narrator says a year: 2011 -> "twenty eleven", "two thousand eleven"; 1981 -> "nineteen eighty one"."""
    hi, lo = divmod(y, 100)
    out = [f"{_two_digits(hi)} {_two_digits(lo)}" if lo >= 10 else f"{_two_digits(hi)} oh {_ONES[lo]}"]
    if 2000 <= y < 2010:
        out = [f"two thousand {_ONES[lo]}".strip() if lo else "two thousand"]
    elif 2010 <= y < 2100:
        out.append(f"two thousand {_two_digits(lo)}")
    return out


def said_aliases(text: str) -> set[str]:
    """The words narration uses for a stamp's or a counter's text: its verdict ("UPHELD" -> "sided with") and its
    date by month and year ("JUNE 30, 2011" -> "june twenty eleven", "june two thousand eleven")."""
    out: set[str] = set()
    for w in re.findall(r"[A-Za-z]+", text):
        out |= set(VERDICT_SAID.get(w.lower(), []))
    for m in re.finditer(r"\b(January|February|March|April|May|June|July|August|September|October|November|December)"
                         r"\s+(?:\d{1,2},?\s+)?((?:19|20)\d\d)\b", text, re.I):
        out |= {f"{m.group(1).lower()} {y}" for y in said_year(int(m.group(2)))}
    return out


def spine_model(spec: dict, placement: dict[str, list[str]] | None = None) -> DiagramModel:
    """A spine_diagram DiagramSpec as a DiagramModel: element aliases from their labels and texts, each state's
    added elements from its `set`/`enter` keys and its words from `what`."""
    els: dict[str, ElementDef] = {}
    spec, close, shown = actor_closeups(spec)
    for e in spec.get("elements") or []:
        words = [str(e.get(k)) for k in ("label", "text", "sub") if e.get(k)]
        aliases = sorted({w.lower() for w in words if len(w) >= 3} | {e["id"].replace("_", " ")} |
                         (said_aliases(" ".join(words)) if e.get("kind") in DEFERRABLE_KINDS else set()))
        els[e["id"]] = ElementDef(e["id"], aliases, e["id"] if e["id"] in (spec.get("foci") or {}) else None, e["id"],
                                  part=e["id"],   # the part a state hides and a later line reveals (props.hide)
                                  foci=close.get(e["id"], {}), spot=e.get("kind") in ACTOR_KINDS,
                                  shown_in=shown.get(e["id"], ()))
    states = []
    for st in spec.get("states") or []:
        sid = st.get("name") or st.get("id")
        adds = sorted(set((st.get("set") or {}).keys()) | {e["id"] for e in spec.get("elements") or [] if e.get("enter") == sid})
        adds = [a for a in adds if a != "*"]
        verbs = [w for w in re.findall(r"[a-z]+", (st.get("what") or "").lower()) if len(w) > 4][:8]
        # a stamp or a counter that enters with the state says its verdict or its figure: it is held back until the
        # line that names it (ep02 S8: UPHELD / JUNE 30, 2011 was on screen at u083, before the ruling is narrated)
        defer = [e["id"] for e in spec.get("elements") or []
                 if e.get("enter") == sid and e.get("kind") in DEFERRABLE_KINDS and e["id"] in adds]
        states.append(StateDef(sid, st.get("what") or "", adds, verbs, list((placement or {}).get(sid, [])),
                               accent=st.get("accent"), deferrable=defer))
    return DiagramModel(component="spine_diagram", name=spec.get("short_title") or spec.get("title") or "the diagram",
                        states=states, elements=els, spec=spec)


# ---------------------------------------------------------------- the episode loaders

def characters_of(text: str) -> list[str]:
    """Proper names said more than once (people and organisations), longest first."""
    names = re.findall(r"\b([A-Z][a-z]+(?:\s+(?:[A-Z][a-z]+|and\s+[A-Z][a-z]+))+)\b", text)
    cnt: dict[str, int] = {}
    for n in names:
        for part in re.split(r",\s*|\s+and\s+", n):
            if len(part.split()) >= 2:
                cnt[part] = cnt.get(part, 0) + 1
    lead = {"And", "By", "In", "So", "That", "On", "The", "If", "But", "At", "When", "Its", "This", "Last", "Now", "Over"}
    clean = {}
    for n, c in cnt.items():
        parts = n.split()
        while parts and parts[0] in lead:
            parts = parts[1:]
        if len(parts) >= 2:
            clean[" ".join(parts)] = clean.get(" ".join(parts), 0) + c
    return sorted(clean, key=lambda x: (-len(x), x))


def load_lab_episode(lab: Path, work: Path, *, video_id: str, title: str, manifests: list[Path],
                     plates: Path | None = None, captures: Path | None = None, sources: Path | None = None,
                     diagram: str | dict | None = "money_pipe", cache_dir: Path | None = None,
                     metaphor_family: str = "") -> Inputs:
    lab, work = Path(lab), Path(work)
    words = load_words(work / "words.json")
    beats_md = (lab / "beats.md").read_text() if (lab / "beats.md").exists() else ""
    chapters, placement = parse_beats(beats_md)
    facts, keys = parse_facts((lab / "facts.md").read_text()) if (lab / "facts.md").exists() else ([], {})
    final = (lab / "final.txt").read_text()
    display = (lab / "final_display.txt").read_text() if (lab / "final_display.txt").exists() else final
    sents = lab_sentences(final, display, words, chapters, facts, placement, para_facts=beat_facts(beats_md))
    src = json.loads(Path(sources).read_text()) if sources and Path(sources).exists() else {}
    ev_src = (src or {}).get("evidence") or {}
    filers = Counter(m.group(1) for e in (ev_src.values() if isinstance(ev_src, dict) else ev_src)
                     for m in [re.match(r"([A-Z][\w .&]+?), Form", str(e.get("credit") or ""))] if m)
    company = filers.most_common(1)[0][0] if filers else ""
    evidence = build_evidence(facts, keys, captures, src, narration=final, company=company)
    assets: list[Asset] = []
    for m in manifests:
        if Path(m).exists():
            assets += load_manifest(Path(m), cache_dir=cache_dir)
    if plates:
        assets += load_plates(Path(plates))
    if diagram == "money_pipe":
        dm = money_pipe_model(placement)
    elif isinstance(diagram, dict):
        dm = spine_model(diagram, placement)
    else:
        dm = None
    return Inputs(video_id=video_id, title=title, words=words, sentences=sents, chapters=chapters, facts=facts,
                  evidence=evidence, assets=assets, diagram=dm, characters=characters_of(display),
                  metaphor_family=metaphor_family)


def load_directed_episode(directed: dict, words: Words, *, video_id: str, assets: list[Asset],
                          evidence: list[Evidence] | None = None, facts: list[Fact] | None = None,
                          diagram: DiagramModel | None = None, titles: dict[str, str] | None = None) -> Inputs:
    sents, chapters = directed_sentences(directed, words, titles)
    if diagram is not None:
        for st in diagram.states:
            st.paras = sorted({s.para for s in sents if s.spine_cue == st.id}) or st.paras
    return Inputs(video_id=video_id, title=directed.get("title") or video_id, words=words, sentences=sents,
                  chapters=chapters, facts=facts or [], evidence=evidence or [], assets=assets, diagram=diagram,
                  characters=list(directed.get("characters") or []) or characters_of(" ".join(s.display for s in sents)),
                  metaphor_family=directed.get("metaphor_family") or "")
