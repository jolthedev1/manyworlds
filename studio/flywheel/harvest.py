"""Mine every judge verdict on disk into gold pairs (fixtures/evals/script_gold/).

Sources (each is optional; a missing file is skipped, never an error):

- `story_gate`: the Story Engine's final gate and critic reads (new script vs the champion, 2-4 judges x 2 orders),
  from each story_v*/final_gate.json (committed) and story_v*/state/story/17_final_gate*.json and
  19_*judge_p*.json (gitignored stashes). A stash name carries `tag(new_text, champion_text)` (pipeline.tag), so the
  texts a stash judged are *verified* by recomputing that hash over every candidate text on disk. An untagged gate
  falls back to its own run's directed script, and is kept only if the judges' quoted "first exit" lines are found
  in the texts they were attributed to.
- `lab_ab`: the script labs' blind A/B runs (script_lab*/ab_runs/*.json, script_lab_v2/state/12_ab*.json,
  pipeline_runs/*/ab_runs/*.json): new vs old, 3-8 judges, a reason each.
- `qualification`: the judge-qualification reads of the frozen gold set (cassette qualify.qual.<judge>.<id>.<ab|ba>),
  one short reason per read. Here the winner is what the judges said, not the side the gold set was built to win.
- `opens`: the ep02 opening test (best and worst of three openings, per judge).

A pair is two texts and the judges' reads of them. Texts are stored once each, by content hash, in
script_gold/texts/, and only when the text is (or is derived deterministically from) a file git tracks: a text that
lives only in a gitignored stash is never written. Judges are recorded by model family only.

    python -m studio.flywheel harvest            rebuild fixtures/evals/script_gold/ from what is on disk
"""
from __future__ import annotations

import hashlib
import json
import re
import subprocess
from collections import Counter
from dataclasses import asdict, dataclass, field
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
GOLD_DIR = ROOT / "fixtures" / "evals" / "script_gold"
EP02 = Path("examples/ep02_aairpass")
CHAMPION_EP02 = EP02 / "script_lab" / "final.txt"
CRITERIA = ("overall", "hook", "held", "character", "ending")


def sha(text: str) -> str:
    return hashlib.sha256(text.strip().encode()).hexdigest()[:16]


def family(model: str) -> str:
    """A judge's model family, never its model ID (the repo is public and model IDs churn)."""
    m = (model or "").lower().split("/")[-1]
    for fam in ("gpt", "gemini", "claude", "kimi", "qwen", "grok", "deepseek", "llama", "mistral", "glm"):
        if fam in m or fam in (model or "").lower():
            return fam
    return re.split(r"[-.0-9]", m)[0] or "unknown"


@dataclass
class Read:
    """One judge's read of a pair, in one order. Sides: 'a' or 'b' (or 'tie')."""
    judge: str             # model family
    order: str             # "ab" (a shown first) or "ba"
    overall: str           # a | b | tie
    criteria: dict = field(default_factory=dict)   # criterion -> a | b | tie
    why: str = ""
    exit_a: str = ""       # where the judge would stop listening to a
    exit_b: str = ""

    def key(self) -> str:
        return f"{self.judge}|{self.order}|{self.overall}|{self.why[:80]}"


@dataclass
class Pair:
    id: str
    source: str            # story_gate | lab_ab | qualification | opens
    group: str             # the story / passage family: pairs in one group are never split across train and test
    a: str                 # text hash
    b: str
    a_label: str
    b_label: str
    a_ref: str = ""        # the tracked file the text comes from
    b_ref: str = ""
    verified: str = ""     # how the texts were tied to the verdicts (hash | path | words | quotes | fixture)
    reads: list[Read] = field(default_factory=list)
    mode: str = ""         # for qualification pairs: the gold set's failure mode

    # ------------------------------------------------------------- derived
    def votes(self) -> dict[str, int]:
        c = Counter(r.overall for r in self.reads)
        return {"a": c["a"], "b": c["b"], "tie": c["tie"]}

    @property
    def winner(self) -> str:
        v = self.votes()
        return "a" if v["a"] > v["b"] else "b" if v["b"] > v["a"] else "tie"

    @property
    def agreement(self) -> float:
        """Share of decisive reads that agree with the winner (1.0 = unanimous)."""
        v = self.votes()
        n = v["a"] + v["b"]
        return round(max(v["a"], v["b"]) / n, 3) if n else 0.0

    def criteria(self) -> dict[str, dict[str, int]]:
        out: dict[str, dict[str, int]] = {}
        for r in self.reads:
            for c, w in r.criteria.items():
                out.setdefault(c, {"a": 0, "b": 0, "tie": 0})
                if w in ("a", "b", "tie"):
                    out[c][w] += 1
        return out

    def criterion_winners(self) -> dict[str, str]:
        return {c: ("a" if v["a"] > v["b"] else "b" if v["b"] > v["a"] else "tie") for c, v in self.criteria().items()}

    def to_json(self) -> dict:
        d = asdict(self)
        d.update(winner=self.winner, votes=self.votes(), agreement=self.agreement, criteria=self.criteria(),
                 criterion_winners=self.criterion_winners())
        return d

    @staticmethod
    def from_json(d: dict) -> "Pair":
        keep = {k: d[k] for k in ("id", "source", "group", "a", "b", "a_label", "b_label", "a_ref", "b_ref",
                                  "verified", "mode") if k in d}
        return Pair(**keep, reads=[Read(**r) for r in d.get("reads", [])])


# ------------------------------------------------------------------ helpers

def _tracked(root: Path) -> set[str] | None:
    """The files git tracks under root, or None when root is not in a git checkout."""
    try:
        out = subprocess.run(["git", "ls-files", "-z"], cwd=root, capture_output=True, check=True).stdout
        return {p for p in out.decode().split("\0") if p}
    except (OSError, subprocess.CalledProcessError):
        return None


def _json(p: Path):
    try:
        return json.loads(p.read_text())
    except (OSError, ValueError):
        return None


def _side(x: str | None, a_names=("new", "a"), b_names=("old", "champion", "b")) -> str:
    x = (x or "").strip().lower()
    return "a" if x in a_names else "b" if x in b_names else "tie" if x == "tie" else ""


def _order(o: str) -> str:
    o = (o or "").lower()
    return "ab" if o.startswith("new") or o == "ab" else "ba"


def quotes(s: str) -> list[str]:
    """Quoted lines in a judge's note: "..." or curly quotes, or '...' (a straight single quote closes only when
    no letter follows it, so an apostrophe inside the quote doesn't end it)."""
    s = s or ""
    out = re.findall(r"[\"“‘]([^\"”’]{12,}?)[\"”’]", s)
    out += re.findall(r"(?<![A-Za-z])'(.{12,}?)'(?![A-Za-z])", s)
    return [q.strip(" .…,") for q in out]


def _norm(t: str) -> str:
    return re.sub(r"\s+", " ", t.replace("’", "'").replace("“", '"').replace("”", '"')).lower()


def quote_score(pair: "Pair", texts: dict[str, str]) -> tuple[int, int]:
    """(found, total): how many quoted first-exit lines appear in the side they were attributed to."""
    found = total = 0
    for r in pair.reads:
        for side, ex in (("a", r.exit_a), ("b", r.exit_b)):
            t = _norm(texts.get(getattr(pair, side), ""))
            for q in quotes(ex):
                total += 1
                found += _norm(q)[:30] in t
    return found, total


def gate_text(directed_json: Path) -> str:
    """The text the Story Engine's judges read: its paragraphs, sentences joined (pipeline.stage_final_gate)."""
    from ..story.schemas import DirectedScriptV4
    s = DirectedScriptV4.model_validate_json(directed_json.read_text())
    return "\n\n".join(" ".join(x.vo for x in p) for p in s.paragraphs())


def said_text(directed_json: Path) -> str:
    from ..story.schemas import DirectedScriptV4
    s = DirectedScriptV4.model_validate_json(directed_json.read_text())
    return " ".join(x.vo for x in s.sentences)


def _tag(*texts: str) -> str:
    return hashlib.sha1("\x00".join(texts).encode()).hexdigest()[:10]


def _gate_reads(fg: dict) -> list[Read]:
    out = []
    for v in fg.get("verdicts", []):
        if "error" in v or not v.get("overall"):
            continue
        out.append(Read(judge=family(v.get("judge", "")), order=_order(v.get("order", "")), overall=_side(v["overall"]),
                        criteria={c: _side(v.get(c)) for c in CRITERIA[1:] if v.get(c)}, why=v.get("why", ""),
                        exit_a=v.get("first_exit_new", ""), exit_b=v.get("first_exit_champion", "")))
    return out


def _lab_reads(d: dict) -> list[Read]:
    out = []
    for v in d.get("verdicts", []) if isinstance(d, dict) else []:
        if not isinstance(v, dict) or "error" in v or not v.get("overall"):
            continue
        crit = {k: _side(w) for k, w in (v.get("criteria") or {}).items()}
        if v.get("watch_to_end"):
            crit["watch_to_end"] = _side(v["watch_to_end"])
        out.append(Read(judge=family(v.get("judge", "")), order=_order(v.get("order", "")), overall=_side(v["overall"]),
                        criteria=crit, why=v.get("reasoning") or v.get("why", ""),
                        exit_a=v.get("first_exit_new") or v.get("click_away_new") or v.get("weakest_new", ""),
                        exit_b=v.get("first_exit_old") or v.get("click_away_old") or v.get("weakest_old", "")))
    return out


# ------------------------------------------------------------------ sources

class Harvest:
    def __init__(self, root: Path = ROOT):
        self.root = Path(root)
        self.tracked = _tracked(self.root)
        self.texts: dict[str, str] = {}      # hash -> text (only committed-derived texts are kept)
        self.refs: dict[str, str] = {}       # hash -> tracked path
        self.pairs: list[Pair] = []
        self.skipped: list[str] = []

    def rel(self, p: Path) -> str:
        return str(Path(p).resolve().relative_to(self.root.resolve()))

    def committed(self, p: Path) -> bool:
        return self.tracked is None or self.rel(p) in self.tracked  # outside git (tests on tmp dirs): trust the caller

    def add_text(self, text: str, src: Path) -> str | None:
        if not self.committed(src):
            return None
        h = sha(text)
        self.texts.setdefault(h, text.strip())
        self.refs.setdefault(h, self.rel(src))
        return h

    def add(self, pair: Pair) -> None:
        if pair.reads:
            self.pairs.append(pair)

    # -------------------------------------------------- the story engine's gate and critic reads
    def story_gates(self, base: Path | None = None) -> None:
        base = self.root / (base or EP02)
        champ_p = self.root / CHAMPION_EP02
        if not champ_p.exists():
            return
        champ = champ_p.read_text()
        champs = {champ, champ.strip(), champ.rstrip("\n")}
        runs = sorted(d for d in base.glob("story_v*") if (d / "directed_script.json").exists())
        cands: dict[str, tuple[Path, str]] = {}   # gate text -> (directed json, said text)
        for d in runs:
            try:
                cands.setdefault(gate_text(d / "directed_script.json"), (d / "directed_script.json", said_text(d / "directed_script.json")))
            except Exception as e:  # noqa: BLE001 - an unreadable run is skipped, said so
                self.skipped.append(f"{d.name}: directed script unreadable ({str(e)[:60]})")
        seen: set[str] = set()
        stashes = sorted({p for d in runs for p in (d / "state" / "story").glob("1[79]_*")
                          if re.search(r"(final_gate|judge_p\d)", p.name)}, key=lambda p: p.name)
        for st in stashes:
            fp = st.name
            if fp in seen:
                continue
            seen.add(fp)
            m = re.search(r"_([0-9a-f]{10})\.json$", st.name)
            if not m:
                continue  # untagged stashes are covered by the committed final_gate.json of their run
            data = (_json(st) or {}).get("data") or {}
            hit = None
            for text, (src, said) in cands.items():
                for c in champs:
                    if _tag(text, c) == m.group(1) or _tag(said, c) == m.group(1):
                        hit = (text, src)
            if not hit:
                self.skipped.append(f"{st.name}: no text on disk hashes to its tag")
                continue
            self._gate_pair(hit[0], hit[1], champ, champ_p, data, kind="critic" if "judge_p" in st.name else "gate",
                            verified="hash")
        for d in runs:   # committed gate reports (the only record of untagged early runs)
            fg = _json(d / "final_gate.json")
            if fg and fg.get("verdicts") and (d / "directed_script.json").exists():
                try:
                    text = gate_text(d / "directed_script.json")
                except Exception:  # noqa: BLE001
                    continue
                self._gate_pair(text, d / "directed_script.json", champ, champ_p, fg, kind="gate", verified="path")

    def _gate_pair(self, text: str, src: Path, champ: str, champ_p: Path, fg: dict, *, kind: str, verified: str) -> None:
        a, b = self.add_text(text, src), self.add_text(champ, champ_p)
        if not a or not b:
            self.skipped.append(f"{self.rel(src)}: text not tracked by git")
            return
        p = Pair(id=f"ep02.{kind}.{a[:8]}", source="story_gate", group="ep02_story", a=a, b=b,
                 a_label=f"{Path(src).parent.name} ({kind})", b_label="ep02 champion", a_ref=self.refs[a],
                 b_ref=self.refs[b], verified=verified, reads=_gate_reads(fg))
        if verified == "path":
            f, t = quote_score(p, self.texts)
            if t and f / t < 0.5:
                self.skipped.append(f"{p.a_label}: only {f}/{t} quoted exits found in the texts: not the pair it judged")
                return
            p.verified = f"quotes {f}/{t}"
        self.add(p)

    # -------------------------------------------------- the script labs' blind A/B runs
    LAB_MAP = {   # ab run -> (new, old) when the run file does not name its texts (checked by word count)
        "examples/ep01_airline_bank/script_lab_v3/ab_runs/final_vs_old.json":
            ("examples/ep01_airline_bank/script_lab_v3/final.txt", "examples/ep01_airline_bank/script.txt"),
        "examples/ep01_airline_bank/script_lab_v3/ab_runs/final_vs_v2.json":
            ("examples/ep01_airline_bank/script_lab_v3/final.txt", "examples/ep01_airline_bank/script_lab_v2/final.txt"),
        "examples/ep01_airline_bank/script_lab_v2/state/12_ab.json":
            ("examples/ep01_airline_bank/script_lab_v2/revisions/r0_final.txt", "examples/ep01_airline_bank/script.txt"),
        "examples/ep01_airline_bank/script_lab_v2/state/12_ab_r1.json":
            ("examples/ep01_airline_bank/script_lab_v2/revisions/r1_final.txt", "examples/ep01_airline_bank/script.txt"),
        "examples/pipeline_runs/how_cash_payers_fund_card_rewards/ab_runs/d1_vs_generic.json":
            ("examples/pipeline_runs/how_cash_payers_fund_card_rewards/drafts/d1.txt",
             "examples/pipeline_runs/how_cash_payers_fund_card_rewards/drafts/generic.txt"),
        "examples/pipeline_runs/how_cash_payers_fund_card_rewards_v2/ab_runs/d1_vs_generic.json":
            ("examples/pipeline_runs/how_cash_payers_fund_card_rewards_v2/drafts/d1.txt",
             "examples/pipeline_runs/how_cash_payers_fund_card_rewards_v2/drafts/generic.txt"),
    }

    @staticmethod
    def _group(path: str) -> str:
        if "ep01" in path:
            return "ep01"
        if "pipeline_runs" in path:
            return path.split("/")[2]
        return "ep02_lab"

    def lab_runs(self) -> None:
        files = sorted(self.root.glob("examples/*/script_lab*/ab_runs/*.json")) + \
            sorted(self.root.glob("examples/*/script_lab*/state/12_ab*.json")) + \
            sorted(self.root.glob("examples/pipeline_runs/*/ab_runs/*.json"))
        for f in files:
            d = _json(f)
            if not isinstance(d, dict) or not d.get("verdicts"):
                continue
            rel = self.rel(f)
            new, old = d.get("new"), d.get("old")
            if not (new and old):
                new, old = self.LAB_MAP.get(rel, (None, None))
            if not (new and old):
                self.skipped.append(f"{rel}: its texts are not on disk")
                continue
            pn, po = self.root / new, self.root / old
            if not (pn.exists() and po.exists()):
                self.skipped.append(f"{rel}: {new} or {old} missing")
                continue
            tn, to = pn.read_text().strip(), po.read_text().strip()
            for want, t in ((d.get("new_words"), tn), (d.get("old_words"), to)):
                if want and abs(len(t.split()) - want) > max(5, 0.01 * want):
                    self.skipped.append(f"{rel}: word count {len(t.split())} != {want}: not the text it judged")
                    break
            else:
                a, b = self.add_text(tn, pn), self.add_text(to, po)
                if not a or not b:
                    self.skipped.append(f"{rel}: text not tracked by git")
                    continue
                self.add(Pair(id=f"lab.{self._group(rel)}.{Path(rel).stem}", source="lab_ab", group=self._group(rel),
                              a=a, b=b, a_label=Path(new).stem, b_label=Path(old).stem, a_ref=self.refs[a],
                              b_ref=self.refs[b], verified="path" if d.get("new") else "words" if d.get("new_words") else "map (lab notes)",
                              reads=_lab_reads(d)))

    # -------------------------------------------------- the judge-qualification reads of the gold set
    def qualification(self, gold_file: Path | None = None) -> None:
        gold_file = gold_file or self.root / "fixtures/evals/script/gold_pairs.jsonl"
        if not gold_file.exists():
            return
        gold = {json.loads(x)["id"]: json.loads(x) for x in gold_file.read_text().splitlines() if x.strip()}
        reads: dict[str, dict[str, Read]] = {}
        for f in sorted(self.root.glob("examples/*/story_v*/cassette/qualify.qual.*.json")):
            d = _json(f) or {}
            m = re.match(r"qualify\.qual\.([^.]+)\.(.+)\.(ab|ba)$", d.get("agent", ""))
            r = d.get("response") or {}
            if not m or m.group(2) not in gold or r.get("winner") not in ("A", "B", "tie"):
                continue
            gid, order = m.group(2), m.group(3)
            # ab: good shown first. Side a = the gold set's good text.
            w = r["winner"]
            side = "tie" if w == "tie" else ("a" if (w == "A") == (order == "ab") else "b")
            fam = family(d.get("model", m.group(1)))
            reads.setdefault(gid, {})[f"{fam}|{order}|{r.get('why', '')[:60]}"] = Read(
                judge=fam, order=order, overall=side, why=r.get("why", ""))
        for gid, rs in sorted(reads.items()):
            g = gold[gid]
            a, b = self.add_text(g["good"], gold_file), self.add_text(g["bad"], gold_file)
            if not a or not b:
                continue
            grp = gid.split(".")[0] if not gid.startswith("hist") else gid
            self.add(Pair(id=f"qual.{gid}", source="qualification", group=f"passage:{grp}", a=a, b=b,
                          a_label=f"{gid} (built good)", b_label=f"{gid} (built bad)", a_ref=self.refs[a],
                          b_ref=self.refs[b], verified="id: the gold set has changed since these reads (gold hash 84f17c9b8334 then)", reads=list(rs.values()), mode=g.get("mode", "")))

    # -------------------------------------------------- the ep02 opening test
    def opens(self) -> None:
        f = self.root / EP02 / "script_lab/ab_runs/opens.json"
        d = _json(f)
        if not isinstance(d, list):
            return
        names = {"main": "open_main", "a": "open_alt_a", "b": "open_alt_b", "alt_a": "open_alt_a", "alt_b": "open_alt_b"}
        texts = {}
        for k, stem in set(names.items()):
            p = self.root / EP02 / f"script_lab/drafts/{stem}.txt"
            if p.exists():
                texts[stem] = (p.read_text().strip(), p)
        by_pair: dict[tuple[str, str], list[Read]] = {}
        for v in d:
            best, worst = names.get(str(v.get("best", "")).lower()), names.get(str(v.get("worst", "")).lower())
            if not best or not worst or best == worst or best not in texts or worst not in texts:
                continue
            x, y = sorted((best, worst))
            by_pair.setdefault((x, y), []).append(Read(judge=family(v.get("judge", "")), order="ab",
                                                       overall="a" if best == x else "b", why=v.get("reasoning", "")))
        for (x, y), rs in sorted(by_pair.items()):
            a, b = self.add_text(*texts[x]), self.add_text(*texts[y])
            if a and b:
                self.add(Pair(id=f"opens.{x}.{y}", source="opens", group="ep02_lab", a=a, b=b, a_label=x, b_label=y,
                              a_ref=self.refs[a], b_ref=self.refs[b], verified="path", reads=rs))

    # -------------------------------------------------- merge and write
    def run(self) -> "Harvest":
        self.story_gates()
        self.lab_runs()
        self.qualification()
        self.opens()
        self.pairs = dedupe(self.pairs)
        return self

    def write(self, out: Path = GOLD_DIR) -> dict:
        out.mkdir(parents=True, exist_ok=True)
        tdir = out / "texts"
        tdir.mkdir(exist_ok=True)
        used = {h for p in self.pairs for h in (p.a, p.b)}
        for old in tdir.glob("*.txt"):
            if old.stem not in used:
                old.unlink()
        for h in sorted(used):
            (tdir / f"{h}.txt").write_text(self.texts[h] + "\n")
        (out / "pairs.jsonl").write_text("".join(json.dumps(p.to_json(), ensure_ascii=False) + "\n" for p in self.pairs))
        summ = summary(self.pairs)
        summ["skipped"] = self.skipped
        (out / "harvest.json").write_text(json.dumps(summ, indent=1) + "\n")
        return summ


def dedupe(pairs: list[Pair]) -> list[Pair]:
    """One pair per unordered text pair; reads merged, identical reads (a stash copied into a later run's state,
    the committed report of the same gate) counted once."""
    out: dict[tuple[str, str], Pair] = {}
    for p in pairs:
        k = tuple(sorted((p.a, p.b)))
        if k not in out:
            out[k] = p
            continue
        q = out[k]
        have = {r.key() for r in q.reads}
        for r in p.reads:
            if q.a != p.a:   # same texts, sides swapped
                r = Read(r.judge, "ba" if r.order == "ab" else "ab", {"a": "b", "b": "a"}.get(r.overall, r.overall),
                         {c: {"a": "b", "b": "a"}.get(w, w) for c, w in r.criteria.items()}, r.why, r.exit_b, r.exit_a)
            if r.key() not in have:
                q.reads.append(r)
                have.add(r.key())
        if p.verified == "hash":
            q.verified = "hash"
    return sorted(out.values(), key=lambda p: (p.source, p.id))


def summary(pairs: list[Pair]) -> dict:
    by = Counter(p.source for p in pairs)
    return {"pairs": len(pairs), "by_source": dict(sorted(by.items())),
            "reads": sum(len(p.reads) for p in pairs),
            "decided": sum(p.winner != "tie" for p in pairs),
            "unanimous": sum(p.agreement == 1.0 for p in pairs),
            "groups": dict(sorted(Counter(p.group for p in pairs).items()))}


# ------------------------------------------------------------------ loading the committed gold

def load(gold_dir: Path = GOLD_DIR) -> tuple[list[Pair], dict[str, str]]:
    f = gold_dir / "pairs.jsonl"
    if not f.exists():
        return [], {}
    pairs = [Pair.from_json(json.loads(x)) for x in f.read_text().splitlines() if x.strip()]
    texts = {p.stem: p.read_text().strip() for p in (gold_dir / "texts").glob("*.txt")}
    return pairs, texts


def harvest(root: Path = ROOT, out: Path | None = GOLD_DIR) -> Harvest:
    h = Harvest(root).run()
    if out is not None:
        h.write(out)
    return h
