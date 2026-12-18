"""StoryEngine v4.1: one author, one voice; critics write notes; every pass must do no harm. Every step is
checkpointed (a restarted container resumes for free).

    rules      hard fact rules compiled from the fact check (cheap model, code-validated regexes)
    material   S1 story mining + carry-through gate (the protagonist has story in the record, or back to angle)
    qualify    judges read the gold set; only qualified judges vote, weighted by accuracy (cached per model)
    architect  S2 competing designs (one in lean mode), each naming the scenes every sequence opens in
    moments    tournaments CHOOSE the hook and cold open (full mode: also the midpoint and the ending)
    draft      the ONE author writes the whole script from the brief (design, scenes, curiosity map, winning
               moments, craft examples); money for two revision passes is reserved before it is paid for
    revise     critics write notes (hard checks, the fact audit, a qualified judge against the champion, and in
               full mode the table read); the author rewrites the whole script; harm.check rejects regressions
    direct     full mode: the director adds display, visual and delivery per sentence; lean: code direction
    factcheck  studio.factcheck's gate; its fixes go in only through the deterministic fact patcher
    judge      the final gate: beat the CURRENT CHAMPION 6 of 8 with qualified judges, both orders

Unspent money of a finished stage rolls into revision. Each boundary re-checks protagonist / angle carry-through.
The run ends with exactly one status (LOCKED, NEEDS_REPAIR, BLOCKED, BUDGET_EXHAUSTED).
"""

from __future__ import annotations

import json
import logging
import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Callable

from pydantic import BaseModel

from ..script_engine import text as T
from ..script_engine.errors import BudgetExceeded
from ..script_engine.runtime import (BLOCKED, BUDGET_EXHAUSTED, LOCKED, NEEDS_REPAIR, Checkpoint, PipelineStop)
from . import architect as A
from . import author as AU
from . import checks as C
from . import craft as CR
from . import directed as D
from . import exemplars as EX
from . import harm as H
from . import judging as J
from . import shape as SH
from . import tableread as TR
from . import writing as W
from . import textkit as K
from .facts import FactSheet, check_rules, compile_rules
from .models import MODES, Mode, StoryRoles, family, pass_estimate

# checks that stand in for attention rather than measure it: their failures become advice, never must-fix notes
PROXY_CHECKS = frozenset({"loops", "plants", "embargo", "numbers", "scenes", "lint", "visual"})
from .schemas import (Architecture, AuthorScript, DirectedScriptV4, RuleList, SentenceEdit, SentenceEdits,
                      SequenceDraft, StoryMaterial)

log = logging.getLogger("studio.story.pipeline")
GOLD_DIR = Path(__file__).with_name("gold")
CHAMPIONS = GOLD_DIR / "champions.json"


class Blob(BaseModel):
    data: Any = None


@dataclass
class StoryInputs:
    story_id: str
    title: str
    facts: FactSheet
    protagonist: str = ""
    thumbnail: str = ""
    promise: str = ""
    brief: str = ""
    series: str = ""
    words: tuple[int, int] = (1500, 2300)
    champion: str = ""  # the current champion script's text ('' = none: the gate is skipped and said so)
    champion_family: str = "anthropic"
    video_id: str = ""
    notes: list[str] = field(default_factory=list)  # send-back notes from a later check: they reach the author brief
    # the packaging contract (studio.ideation; studio.schemas.creative.HookContract): the title, thumbnail picture and
    # promise the viewer clicked on, paid by payoff_by_s. It reaches the miner, the architect, the hook and cold-open
    # writers and the author; code drops hooks that break it, penalises opens, checks the script and rejects passes
    # that add contract problems. None = no contract (every prompt and checkpoint is as before).
    hook_contract: Any = None


@dataclass
class Result:
    status: str
    reasons: list[str]
    stage: str
    script: DirectedScriptV4 | None = None
    report: C.Report | None = None
    extra: dict = field(default_factory=dict)


class StoryEngine:
    def __init__(self, client, inputs: StoryInputs, out: Path, *, mode: str | Mode = "lean", roles: StoryRoles | None = None,
                 ledger=None, gate: Callable[..., dict] | None = None, qualify_force: bool = False,
                 gold_subset: bool = True, skip_factgate: bool = False, qual_cache: Path | None = None,
                 champions: Path | None = None, polish: int = 0, judge_script: Path | None = None,
                 rework: bool = False):
        self.client, self.x, self.out = client, inputs, Path(out)
        self.polish = polish  # polish rounds after a near-miss at the final gate (polish_round)
        self.judge_script = judge_script  # a saved AuthorScript to gate as it stands (no draft, no revision)
        self.rework = rework  # with judge_script: run the open and ending splice passes on it before the gates
        self.hook_image = ""  # the image the winning hook rests on (the ending pays it off)
        self.hook_beat_bar: bool | None = None  # did the winning cold open beat the champion's open (None: no bar)
        self.mode = MODES[mode] if isinstance(mode, str) else mode
        self.roles = roles or StoryRoles.for_mode(self.mode.name)
        self.ledger = ledger if ledger is not None else client.ledger
        self.ck = Checkpoint(self.out, "story")
        self.gate_fn = gate
        self.qualify_force, self.gold_subset, self.skip_factgate = qualify_force, gold_subset, skip_factgate
        self.qual_cache = qual_cache or J.QUAL_FILE
        self.champions = champions or CHAMPIONS
        self.log: list[str] = []
        self.tourneys: dict[str, dict] = {}
        self.fs = inputs.facts
        self.lead = self.roles["lead"]
        self.lead_family = family(self.lead)
        self.material: StoryMaterial | None = None
        self.arch: Architecture | None = None
        self.arch_entry = ""
        self.protected: list[str] = []
        self.hook_para = None
        self.brief_text = ""
        self.apre = ""
        self.passes: list[dict] = []
        self.rolled: set[str] = set()
        self.weights: dict[str, float] = {}
        self.judges: list[str] = []
        self.qual: dict[str, J.JudgeRecord] = {}
        self.gold: list[J.GoldPair] = []
        self.contract = inputs.hook_contract
        if isinstance(self.contract, dict):
            from ..schemas.creative import HookContract
            self.contract = HookContract.model_validate(self.contract)
        self.cfg = C.CheckConfig(story_id=self._story_key(), words=inputs.words, directed=False,
                                 contract=self.contract, contract_facts=[f.text for f in A.sayable(self.fs)])
        self.out.mkdir(parents=True, exist_ok=True)

    # ------------------------------------------------------------ helpers

    def _story_key(self) -> str:
        """The corpus 'story' this run retells (its own past versions are excluded from the 5-gram check)."""
        corp = C.load_corpus()
        for ep in corp.get("episodes", []):
            if ep.get("story") and (ep["story"] in self.x.story_id or ep["id"] in self.x.story_id):
                return ep["story"]
        return self.x.story_id

    def note(self, msg: str) -> None:
        log.info(msg)
        self.log.append(msg)

    def stash(self, name: str, fn: Callable[[], Any]) -> Any:
        return self.ck.step(name, Blob, lambda: Blob(data=fn())).data

    def gate_carry(self, stage: str, **kw) -> None:
        probs = A.carry_through(stage, self.x.protagonist, **kw)
        if probs:
            (self.out / "carry_through.md").write_text("# Carry-through failed\n\n" + "\n".join(f"- {p}" for p in probs) + "\n")
            raise PipelineStop(NEEDS_REPAIR, probs + ["the angle's protagonist did not survive this stage: re-run the "
                                                      "angle stage (or research the protagonist) before writing"], stage)
        self.note(f"carry-through ok at {stage}")

    def panel(self, stage: str, exclude: set[str], per_pair: int | None = None) -> J.Panel:
        js = [j for j in self.judges if family(j) not in exclude] or list(self.judges)
        return J.Panel(self.client, js, self.weights, stage=stage, per_pair=per_pair or self.mode.judges_per_pair)

    def tourney(self, name: str, stage: str, cands: list[J.Candidate], criterion: str, context: str = "",
                kind: str = "swiss", per_pair: int | None = None, stash_tag: str = "") -> list[str]:
        """A checkpointed tournament; on a spent budget it ranks on the votes it has (or keeps the input order)."""
        if len(cands) <= 1:
            return [c.id for c in cands]

        def run():
            p = self.panel(stage, set(), per_pair)
            try:
                r = J.round_robin(p, cands, criterion, context, tag=name) if kind == "rr" else \
                    J.swiss(p, cands, criterion, context, rounds=self.mode.swiss_rounds, tag=name)
                return r.to_dict()
            except BudgetExceeded as e:
                self.note(f"{name}: budget ran out mid-tournament ({str(e)[:100]}); ranking on {len(p.votes)} votes")
                if not p.votes:
                    return {"ranking": [c.id for c in cands], "strengths": {}, "se": {}, "log": ["no votes (budget)"], "votes": []}
                ids, bt, se = J._rank(p, cands, p.votes)
                return {"ranking": ids, "strengths": bt, "se": se, "log": ["partial (budget)"], "votes": [v.__dict__ for v in p.votes]}
        d = self.stash(f"t_{self.akey()}{name}" + (f"_{stash_tag}" if stash_tag else ""), run)
        self.tourneys[name] = {k: d[k] for k in ("ranking", "strengths", "se", "log")} | {"n_votes": len(d.get("votes", [])),
                                                                                         "votes": d.get("votes", []),
                                                                                         "candidates": {c.id: c.text[:400] for c in cands}}
        return d["ranking"]

    @staticmethod
    def tag(*texts: str) -> str:
        """A short content hash for checkpoint names whose inputs change between runs (a script, a notes page): a
        rerun must never replay a revision, an audit or a verdict made for different text."""
        import hashlib
        return hashlib.sha1("\x00".join(texts).encode()).hexdigest()[:10]

    @staticmethod
    def said(s: DirectedScriptV4) -> str:
        return " ".join(x.vo for x in s.sentences)

    def akey(self) -> str:
        """Checkpoints after the design is chosen are keyed to it: a different winner never reuses another
        design's moments or sequences. With a packaging contract, to the contract too."""
        return (f"{self.arch_entry}_" if self.arch_entry else "") + (f"{self.ctag()}_" if self.contract else "")

    def ctag(self) -> str:
        """A short hash of the packaging contract ('' without one): every checkpoint a contract changes carries it."""
        return self.tag(self.contract.model_dump_json()) if self.contract is not None else ""

    def contract_block(self) -> str:
        if self.contract is None:
            return ""
        from ..ideation.contract import brief_block
        return brief_block(self.contract)

    def contract_problems(self, text: str, image: bool = True) -> list[str]:
        return W.contract_problems(text, self.contract, self.cfg.contract_facts, image=image)

    def contract_report(self, s: DirectedScriptV4) -> dict:
        """contract_report.json: the final narration against the packaging contract, and the design's own verdict."""
        from ..ideation.contract import image_terms
        said = self.said(s)
        n = int(self.contract.payoff_by_s * 155 / 60)
        d = {"contract": self.contract.model_dump(), "window_words": n, "opening": " ".join(said.split()[:n]),
             "image_terms": image_terms(self.contract, self.cfg.contract_facts),
             "problems": self.contract_problems(said),
             "design_problems": A.contract_problems(self.arch, self.contract, self.fs) if self.arch else [],
             "kept": not self.contract_problems(said)}
        (self.out / "contract_report.json").write_text(json.dumps(d, indent=1))
        self.note(f"packaging contract: {'kept' if d['kept'] else 'BROKEN: ' + '; '.join(d['problems'])}")
        return d

    def prefix(self, arch: Architecture | None = None) -> str:
        mat = json.dumps(self.material.model_dump(), separators=(",", ":")) if self.material else "{}"
        return W.prefix(self.fs, mat, arch)

    def checks(self, s: DirectedScriptV4, *, directed: bool = False) -> C.Report:
        self.cfg.directed = directed
        return C.run_all(s, self.arch, self.fs, self.cfg)

    @staticmethod
    def nhard(r: C.Report) -> int:
        return len(r.hard)

    # ------------------------------------------------------------ stages

    def stage_rules(self) -> None:
        if not self.fs.raw_verified and not self.fs.raw_fixes and not self.fs.do_not_say:
            return
        rl = self.ck.step(f"01_rules_{self.tag(self.fs.raw_verified, self.fs.raw_fixes, json.dumps(self.fs.do_not_say, default=str))}", RuleList,
                          lambda: check_rules(compile_rules(self.client, self.roles["miner"], self.fs)))
        self.fs.rules = rl.rules
        self.note(f"rules: {len(rl.rules)} hard fact rules, {sum(len(r.forbidden) for r in rl.rules)} regexes")

    def stage_material(self) -> None:
        self.gate_carry("research", fs=self.fs)
        brief = self.x.brief + (f"\n\n{self.contract_block()}\nMine the record for the thumbnail's picture: every "
                                "fact that shows it is story material." if self.contract else "")
        m = self.ck.step(f"02_material_{self.tag(self.fs.prompt_block(), self.x.title, brief, self.x.protagonist)}",
                         StoryMaterial, lambda: A.mine(
            self.client, self.roles["miner"], self.fs, title=self.x.title, brief=brief, protagonist=self.x.protagonist))
        m, dropped = A.clean_material(m, self.fs)
        for d in dropped:
            self.note(f"material dropped: {d}")
        self.material = m
        self.gate_carry("material", material=m)
        (self.out / "material.json").write_text(m.model_dump_json(indent=1))

    def stage_qualify(self) -> None:
        gold = J.gold_set()
        if self.gold_subset:
            gold = gold_subset(gold)
        self.gold = gold
        pool = list(self.roles["judges"])
        try:
            self.qual = J.qualify(self.client, pool, gold, force=self.qualify_force, stage="qualify",
                                  cache=self.qual_cache)
        except BudgetExceeded as e:
            raise PipelineStop(BUDGET_EXHAUSTED, [f"judge qualification could not finish: {e}"], "qualify")
        self.judges = [j for j, r in self.qual.items() if r.qualified()]
        self.weights = {j: self.qual[j].weight for j in self.judges}
        (self.out / "judge_qualification.md").write_text(J.qualification_md(self.qual, gold))
        self.note(f"qualified judges: {self.judges or 'NONE'}")
        if len(self.judges) < 2:
            # fall back to the best two by accuracy for the INTERNAL tournaments only; the final gate still demands
            # qualified judges and says so
            ranked = sorted(self.qual, key=lambda j: -(self.qual[j].accuracy + self.qual[j].consistency))
            self.judges = ranked[:2]
            self.weights = {j: self.qual[j].weight for j in self.judges}
            self.note(f"fewer than 2 qualified judges; internal tournaments use the best two: {self.judges}")

    def ctx(self) -> dict:
        return dict(title=self.x.title, thumbnail=self.x.thumbnail, promise=self.x.promise, brief=self.x.brief,
                    protagonist=self.x.protagonist, words=self.x.words, wpm=155, series=self.x.series,
                    past=self._past(), contract=self.contract_block())

    def _past(self) -> str:
        corp = C.load_corpus()
        return "\n".join(f"- {ep['id']}: thesis \"{ep['thesis']}\"; ending \"{ep['ending']}\"; shape {ep.get('fingerprint')}"
                         for ep in corp.get("episodes", []))

    def stage_architect(self) -> None:
        entries = list(CR.ENTRIES)[: self.mode.architectures]
        pre = self.prefix(None)
        designs: dict[str, Architecture] = {}
        for k, e in enumerate(entries):
            def one(e=e, k=k):
                a = A.apply_contract(A.design(self.client, self.roles["architect"], e, pre, self.ctx(),
                                              agent=f"architect.e{k + 1}.{e}"), self.contract)
                for r in range(2):
                    probs = A.problems(a, self.fs, words=self.x.words, wpm=155, protagonist=self.x.protagonist,
                                       contract=self.contract)
                    if not probs:
                        break
                    self.note(f"design {e} round {r}: {len(probs)} problems: {probs[:4]}")
                    try:
                        a = A.apply_contract(A.repair(self.client, self.roles["architect"], a, probs, pre, self.ctx(),
                                                      agent=f"architect.e{k + 1}.{e}.fix{r + 1}"), self.contract)
                    except BudgetExceeded as ex:
                        # a paid-for design with known problems beats no design: keep it, report what remains
                        self.note(f"design {e}: repair round {r + 1} not affordable ({ex}); keeping the design")
                        break
                return a
            try:
                designs[e] = A.apply_contract(self.ck.step(f"03_arch_{e}" + (f"_{self.ctag()}" if self.contract else ""),
                                                           Architecture, one), self.contract)
            except BudgetExceeded as ex:
                self.note(f"architecture {e} skipped: {ex}")
        if not designs:
            raise PipelineStop(BUDGET_EXHAUSTED, ["no architecture could be designed within the budget"], "architect")
        probs = {e: A.problems(a, self.fs, words=self.x.words, wpm=155, protagonist=self.x.protagonist,
                               contract=self.contract) for e, a in designs.items()}
        ok = {e: a for e, a in designs.items() if not [p for p in probs[e] if "carry" in p or "protagonist is" in p]}
        if not ok:
            self.gate_carry("architecture", arch=next(iter(designs.values())))
        # a design that honours the packaging contract beats one that does not, whatever the vote
        kept = {e: a for e, a in ok.items() if not [p for p in probs[e] if p.startswith("contract:")]}
        if self.contract is not None and kept and len(kept) < len(ok):
            self.note(f"designs {sorted(set(ok) - set(kept))} break the packaging contract; choosing among {sorted(kept)}")
            ok = kept
        for e in ok:
            for p in probs[e]:
                if p.startswith("contract:"):
                    self.note(f"design {e} still breaks the packaging contract after repair: {p}")
        cands = [J.Candidate(e, A.summary_md(a, full=False), self.lead_family) for e, a in ok.items()]
        crit = CR.ARCH_CRITERION.format(title=self.x.title)
        self.arch_entry = ""
        ranking = self.tourney("architecture", "architect", cands, crit, kind="rr")
        # code problems break ties against a design: a design with fewer unresolved problems wins a near-tie
        best = ranking[0]
        if len(ranking) > 1 and len(probs[best]) > len(probs[ranking[1]]) + 2:
            self.note(f"design {best} won the vote but has {len(probs[best])} code problems; using {ranking[1]}")
            best = ranking[1]
        self.arch = ok[best]
        self.arch_entry = best
        self.note(f"architecture: {best} (remaining code problems: {probs[best]})")
        self.gate_carry("architecture", arch=self.arch)
        (self.out / "architecture.json").write_text(self.arch.model_dump_json(indent=1))
        md = "# Architecture\n\n" + f"Winner: **{best}** of {list(designs)}\n\n" + A.summary_md(self.arch) + \
             "\n## Unresolved code notes\n\n" + ("\n".join(f"- {p}" for p in probs[best]) or "- none") + "\n\n## Other designs\n\n" + \
             "\n".join(A.summary_md(a, full=False) for e, a in designs.items() if e != best)
        (self.out / "architecture.md").write_text(md)
        self.cfg.fingerprint = {"open": CR.ENTRIES.get(best, best), "midpoint": self.arch.midpoint,
                                "ending": self.arch.ending_image, "stake": self.arch.viewer_seat}

    def stage_moments(self) -> dict:
        a = self.arch
        pre = self.prefix(a)
        m = self.mode
        writers = self.roles.writers(m.hook_writers)
        # --- hooks
        cands = []
        for w in writers:
            try:
                hs = self.ck.step(f"04_{self.akey()}hooks_{family(w)}", W.Hooks, lambda w=w: W.hooks(
                    self.client, w, m.hooks_per_writer, pre, title=self.x.title, thumbnail=self.x.thumbnail, arch=a,
                    agent=f"moments.hooks.{family(w)}", contract=self.contract_block()))
            except BudgetExceeded as e:
                self.note(f"hooks from {w} skipped: {e}")
                continue
            except Exception as e:  # noqa: BLE001 - a diversity writer failing is not the run's failure
                self.note(f"hooks from {w} failed: {str(e)[:160]}")
                continue
            for k, h in enumerate(hs.hooks):
                pr = W.hook_problems(h.text, a, self.fs)
                if pr:
                    self.note(f"hook {family(w)}{k} dropped: {pr}")
                    continue
                img = W.image_key(h.image, h.text)
                if any(W.same_image(img, c.meta["image"]) for c in cands if c.family == family(w)):
                    self.note(f"hook {family(w)}{k} dropped: same image as another of its writer's hooks ({img[:60]})")
                    continue
                cands.append(J.Candidate(f"H.{family(w)}.{k}", h.text, family(w),
                                         {"lens": h.lens, "p": h.probability, "image": img, "facts": list(h.facts),
                                          "contract": self.contract_problems(h.text)}))
        if not cands:
            raise PipelineStop(NEEDS_REPAIR, ["no hook survived the code checks"], "moments")
        if self.contract is not None:
            # hooks that break the packaging contract never enter the rounds, unless none keeps it (then all
            # compete and the cold open, which has the contract's full window, must pay it)
            paid = [c for c in cands if not c.meta["contract"]]
            for c in cands:
                if c.meta["contract"] and paid:
                    self.note(f"hook {c.id} dropped: {c.meta['contract']}")
            if paid:
                cands = paid
            else:
                self.note(f"no hook keeps the packaging contract ({cands[0].meta['contract']}); all {len(cands)} "
                          "compete and the cold opens are held to it")
        # the cold-open checklist (a person, a place, a date, an object, a money figure, a question in the first
        # 60 words; studio.story.shape): hooks with 5+ of 6 compete, unless fewer than two have it
        scores = {c.id: W.cold_open_score(c.text)[0] for c in cands}
        keep = W.keep_cold_opens(scores)
        for c in cands:
            c.meta["cold_open"] = scores[c.id]
            if c.id not in keep:
                self.note(f"hook {c.id} dropped: cold open checklist {scores[c.id]}/6 "
                          f"(missing {', '.join(W.cold_open_score(c.text)[1])})")
        cands = [c for c in cands if c.id in keep] or cands
        ranking = self.tourney("hooks", "moments", cands, CR.HOOK_CRITERION.format(title=self.x.title))
        by = {c.id: c for c in cands}
        # the cold opens are built on the best hooks on DIFFERENT images (v4.6 expanded two O'Hare datelines)
        top = [by[i] for i in W.top_distinct(ranking, {c.id: c.meta["image"] for c in cands}, 2)] or [by[ranking[0]]]
        # --- cold opens: the lead expands the top hooks
        opens: dict[str, SequenceDraft] = {}
        per = max(1, m.cold_opens // len(top))
        for h in top:
            for k in range(per):
                oid = f"O.{h.id}.{k}"
                try:
                    d = self.ck.step(f"05_{self.akey()}open_{oid}", SequenceDraft, lambda h=h, oid=oid: W.cold_open(
                        self.client, self.lead, pre, h.text, title=self.x.title, arch=a, agent=f"moments.open.{oid}",
                        contract=self.contract_block()))
                except BudgetExceeded as e:
                    self.note(f"cold open {oid} skipped: {e}")
                    continue
                opens[oid] = d
        if not opens:
            raise PipelineStop(BUDGET_EXHAUSTED, ["no cold open could be written within the budget"], "moments")
        probs = {o: W.open_problems(d, a, self.fs) + self.contract_problems(" ".join(
            s.vo for p in d.paragraphs for s in p.sentences)) for o, d in opens.items()}
        for o, p in probs.items():
            if p:
                self.note(f"cold open {o}: {p}")
        fewest = min(len(p) for p in probs.values())
        keep = {o: d for o, d in opens.items() if len(probs[o]) <= fewest + 1}
        oc = [J.Candidate(o, "\n\n".join(" ".join(s.vo for s in p.sentences) for p in d.paragraphs), self.lead_family)
              for o, d in keep.items()]
        # the champion's own opening, cut to the same length, is a candidate: the bar our opens must clear. A hook
        # that cannot beat it is not locked (the revisions and the open pass may replace it). Two judges a pair:
        # one judge's two reads of one pair (v4.6: 2 votes, strengths +-1.28 with se 1.40) is a coin toss.
        bar = champion_open(self.x.champion, sum(len(c.text.split()) for c in oc) / len(oc)) if self.x.champion else ""
        if bar:
            oc.append(J.Candidate("BAR", bar, self.x.champion_family))
        r = self.tourney("cold_open_bar" if bar else "cold_open", "moments", oc,
                         CR.OPEN_CRITERION.format(title=self.x.title), kind="rr", per_pair=max(2, m.judges_per_pair))
        own = [o for o in r if o != "BAR"]
        locked_open = keep[own[0]]
        if bar:
            t = self.tourneys["cold_open_bar" if bar else "cold_open"]
            self.hook_beat_bar = bar_beaten(t.get("votes", []), own[0])
            self.note(f"cold open {own[0]} {'beat' if self.hook_beat_bar else 'did NOT beat'} the champion's open "
                      f"head to head")
        win_hook = next((h for h in top if own[0].startswith(f"O.{h.id}.")), by[ranking[0]])
        self.hook_image = win_hook.meta.get("image", "")
        # --- midpoint and ending passages (the lead writes N versions; the judges pick)
        mid = self._passage_moment("midpoint", CR.MIDPOINT_KINDS, m.midpoints, f"midpoint turn around 50%: {a.midpoint}", pre)
        end = self._passage_moment("ending", CR.ENDING_KINDS, m.endings,
                                   f"final minute: answer the central question in one line, then the final image "
                                   f"({a.ending_image}) and the series hook ({a.series_hook})", pre)
        # the hook paragraph won two tournaments: it is locked verbatim (restore_hook); only a fact fix may change it
        self.protected = [x.vo.strip() for x in locked_open.paragraphs[0].sentences if x.vo.strip()]
        if self.hook_beat_bar is False:
            self.protected = []
            self.note("the hook is NOT locked: it lost to the champion's open")
        return {"open": locked_open, "open_id": own[0], "hook": win_hook.text, "midpoint": mid, "ending": end}

    def _passage_moment(self, what: str, kinds: list[str], n: int, where: str, pre: str) -> str:
        if n <= 0:
            return ""
        try:
            ps = self.ck.step(f"06_{self.akey()}{what}", W.Passages, lambda: W.moment_passages(
                self.client, self.lead, pre, kinds, n, what=what, where=where, arch=self.arch, agent=f"moments.{what}"))
        except BudgetExceeded as e:
            self.note(f"{what} passages skipped: {e}")
            return ""
        cands = []
        for k, p in enumerate(ps.passages):
            bad = [rid for rid, rx in self.fs.forbidden() if rx.search(p.text)]
            if re.search(r"\d", p.text) or bad:
                self.note(f"{what} {k} dropped (digits or fact rule {bad})")
                continue
            cands.append(J.Candidate(f"{what[:3].upper()}{k}", p.text, self.lead_family, {"kind": p.kind}))
        if not cands:
            return ""
        r = self.tourney(what, "moments", cands, CR.MOMENT_CRITERION.format(what=what.upper()),
                         context=f"THE DESIGN\n{A.summary_md(self.arch, full=False)}", kind="swiss" if len(cands) > 4 else "rr")
        return next(c.text for c in cands if c.id == r[0])

    # ------------------------------------------------------------ splice passes: the open and the ending

    def final_passes(self, s: DirectedScriptV4, label: str, force_open: bool = False) -> DirectedScriptV4:
        """The open pass (unless the locked hook already beat the champion's open) and the ending pass."""
        try:
            if force_open or self.hook_beat_bar is not True:
                s = self.splice_pass(s, "open", label)
            s = self.splice_pass(s, "end", label)
        except BudgetExceeded as e:
            self.note(f"splice passes ({label}) stopped: {e}")
        return s

    def splice_pass(self, s: DirectedScriptV4, where: str, label: str) -> DirectedScriptV4:
        """Replace the first paragraph (where="open") or the last (where="end") of a finished script by the winner
        of a pairwise round robin judged IN CONTEXT (each version is read with the same surrounding paragraphs), with
        the paragraph as it stands as a candidate: a new version must beat it on merit, and a weak incumbent is
        never protected by a lock. Writers give sharply different versions, each on one concrete image; code drops
        framing, morals, closing questions and same-image duplicates. harm.check vets the spliced script."""
        n = self.mode.splice_per_writer
        ps = s.paragraphs()
        if n <= 0 or len(ps) < 4:
            return s
        idx = 0 if where == "open" else len(ps) - 1
        inc_text = " ".join(x.vo for x in ps[idx])
        opening = " ".join(x.vo for x in ps[0])
        image = self.hook_image or opening
        pre = self.prefix(self.arch)
        said = self.tag(self.said(s))
        rules = self.tag(CR.IMAGE_RULE if where == "open" else CR.ENDING_RULE)[:6]  # a new rule never replays old answers
        regions: dict[str, list] = {}
        cands: list[J.Candidate] = [J.Candidate(f"{where}.asis", inc_text, self.lead_family, {"image": "(as it stands)"})]
        for w in self.roles.writers(self.mode.hook_writers):
            try:
                sp = self.ck.step(f"22_{self.akey()}{where}_{label}_{family(w)}_{said}_{rules}", W.Splices,
                                  lambda w=w: W.splice_candidates(self.client, w, pre, s, where, n, title=self.x.title,
                                                                  agent=f"revise.{where}.{label}.{family(w)}",
                                                                  image_hint=image, contract=self.contract_block()))
            except BudgetExceeded as e:
                self.note(f"{where} pass ({label}): {w} not paid for: {e}")
                continue
            except Exception as e:  # noqa: BLE001 - one writer failing is not the pass's failure
                self.note(f"{where} pass ({label}): {w} failed: {str(e)[:160]}")
                continue
            for k, c in enumerate(sp.candidates[:n]):
                text = " ".join(W.para_text(p) for p in c.paragraphs).strip()
                if not text:
                    continue
                pr = [x for x in W.hook_problems(text, self.arch, self.fs) if x != "too long"] if where == "open" else \
                    W.ending_problems(text, image, self.x.protagonist, person=SH.opening_person(SH.Script(opening), SH.inputs(self.arch)["people"]),
                                      values=SH.said_values(self.said(s))) + \
                    [x for x in W.hook_problems(text, self.arch, self.fs) if x.startswith(("digits", "fact rule", "signature"))]
                if len(text.split()) > (90 if where == "open" else 150):
                    pr.append("too long")
                if where == "open" and self.contract is not None:
                    # the new first paragraph and what follows it must still pay the package inside its seconds;
                    # a version that adds a contract problem the opening as it stands does not have is dropped
                    rest = " ".join(" ".join(x.vo for x in p) for p in ps[1:3])
                    before = set(self.contract_problems(inc_text + " " + rest))
                    pr += [x for x in self.contract_problems(text + " " + rest) if x not in before]
                if where == "open":
                    # the cold-open checklist: a version that scores below 5 of 6 AND below the opening as it stands
                    # is dropped (the salad-oil open pass swapped in a Friday inventory with no money and no year)
                    nxt = " ".join(" ".join(x.vo for x in p) for p in ps[1:2])
                    new_sc = W.cold_open_score(text + " " + nxt)[0]
                    if new_sc < min(5, W.cold_open_score(inc_text + " " + nxt)[0]):
                        pr.append(f"cold open checklist {new_sc}/6, below the opening as it stands")
                img = W.image_key(c.image, text)
                if any(W.same_image(img, o.meta["image"]) for o in cands[1:]):
                    pr.append("same image as another version")
                cid = f"{where}.{family(w)}.{k}"
                if pr:
                    self.note(f"{where} pass ({label}): {cid} dropped: {pr}")
                    continue
                cands.append(J.Candidate(cid, text, family(w), {"image": img}))
                regions[cid] = c.paragraphs
        if len(cands) < 2:
            self.note(f"{where} pass ({label}): no version survived the code checks; the {where} stands")
            return s
        # judged in context: the same neighbouring paragraphs around every version
        if where == "open":
            after = "\n\n".join(" ".join(x.vo for x in p) for p in ps[1:3])
            judged = [J.Candidate(c.id, c.text + "\n\n(the script continues, the same for both)\n" + after, c.family)
                      for c in cands]
            crit = CR.OPEN_PASS_CRITERION.format(title=self.x.title)
        else:
            before = "\n\n".join(" ".join(x.vo for x in p) for p in ps[-3:-1])
            judged = [J.Candidate(c.id, "(the script opened with)\n" + opening + "\n\n(...)\n\n" + before +
                                  "\n\n(the ending)\n" + c.text, c.family) for c in cands]
            crit = CR.ENDING_PASS_CRITERION.format(title=self.x.title)
        r = self.tourney(f"{where}_{label}", "revise", judged, crit, kind="rr" if len(judged) <= 6 else "swiss",
                         per_pair=max(2, self.mode.judges_per_pair), stash_tag=self.tag(*[c.text for c in judged]))
        win = r[0]
        win_image = next(c.meta["image"] for c in cands if c.id == win)
        tn = self.tourneys.get(f"{where}_{label}")
        if tn is not None:  # log the versions themselves, not the shared context around them
            tn["candidates"] = {c.id: c.text for c in cands}
            tn["images"] = {c.id: c.meta["image"] for c in cands}
        if win == f"{where}.asis":
            self.note(f"{where} pass ({label}): the {where} as it stands won the round robin; kept")
            return s
        # the bar: our own round robin does not predict the final gate (ep02: the in-context open and ending
        # winners lost to the champion as often as the paragraphs they replaced). With a champion, the winner and
        # the paragraph as it stands each meet the champion's own paragraph, in the same context; the winner goes
        # in only if it does strictly better against it.
        if self.x.champion.strip():
            cps = [p.strip() for p in re.split(r"\n\s*\n", self.x.champion) if p.strip()]
            bar_txt = cps[0] if where == "open" else cps[-1]
            jw = {c.id: c for c in judged}
            bar = J.Candidate("BAR", judged[0].text.replace(cands[0].text, bar_txt, 1), self.x.champion_family)
            pairs = [(jw[win], bar), (jw[f"{where}.asis"], bar)]

            def bar_run():
                p = self.panel("revise", set(), max(2, self.mode.judges_per_pair))
                try:
                    p.compare_many(pairs, crit, tag=f"{where}_{label}_bar")
                except BudgetExceeded as e:
                    self.note(f"{where} pass ({label}): the bar was cut short: {str(e)[:100]}")
                return [v.__dict__ for v in p.votes]
            votes = self.stash(f"t_{self.akey()}{where}_{label}_bar_{self.tag(jw[win].text, bar.text, jw[f'{where}.asis'].text)}", bar_run)
            sw, sa = bar_score(votes, win), bar_score(votes, f"{where}.asis")
            self.tourneys.setdefault(f"{where}_{label}", {})["bar"] = {"winner": win, "winner_vs_bar": sw, "asis_vs_bar": sa,
                                                                         "votes": len(votes)}
            if sw <= sa:
                self.note(f"{where} pass ({label}): {win} did no better against the champion's {where} than the {where} "
                          f"as it stands ({sw:+d} vs {sa:+d}); kept")
                return s
            self.note(f"{where} pass ({label}): {win} beat the bar ({sw:+d} vs {sa:+d} against the champion's {where})")
        drafts = D.to_drafts(s)
        seq, d = drafts[0] if where == "open" else drafts[-1]
        pi = 0 if where == "open" else len(d.paragraphs) - 1
        old = d.paragraphs[pi]
        new = W.carry_events(ps[idx], regions[win])
        new = [p.model_copy(deep=True) for p in new]
        new[0].link = "OPEN" if where == "open" else (old.link if old.link != "OPEN" else "THEREFORE")
        for p in new[1:]:
            if p.link == "OPEN":
                p.link = "THEREFORE"
        d.paragraphs[pi:pi + 1] = new
        s2 = D.assemble(story_id=self.x.story_id, title=self.x.title, promise=self.arch.promise, arch=self.arch,
                        drafts=drafts, series=self.x.series)
        rep, rep2 = self.checks(s), self.checks(s2)
        keep_protected = self.protected
        if where == "open":
            self.protected = []  # the open is being replaced on purpose: the lock must not veto it
        hm = self.harm(s2, s, self.real_hard(rep2), self.real_hard(rep))
        self.protected = keep_protected
        self.passes.append({"pass": f"{where}.{label}", "accepted": hm.ok, "hard": len(rep2.hard), **hm.metrics,
                            "harm": hm.problems or hm.notes, "addressed": [f"{win}: {win_image}"]})
        if not hm.ok:
            self.note(f"{where} pass ({label}): {win} REJECTED by the harm check: {hm.problems}")
            return s
        self.note(f"{where} pass ({label}): {win} replaced the {where} ({win_image[:80]})")
        if where == "open":
            self.hook_para = D.to_drafts(s2)[0][1].paragraphs[0]
            self.protected = [x.vo.strip() for x in s2.paragraphs()[0] if x.vo.strip()]
            self.hook_image = win_image
        return s2

    # ------------------------------------------------------------ budget flow

    def roll(self, stage: str) -> None:
        """A finished stage's unspent money moves to revision, the stage that turns a draft into a script."""
        caps = getattr(self.ledger, "caps", None)
        if not isinstance(caps, dict) or stage not in caps or "revise" not in caps or stage in self.rolled:
            return
        self.rolled.add(stage)
        left = round(caps[stage] - self.ledger.spent(stage), 4)
        if left > 0.005:
            caps[stage] = round(caps[stage] - left, 4)
            caps["revise"] = round(caps["revise"] + left, 4)
            self.note(f"budget: ${left:.2f} unspent in {stage} rolls into revision (now ${caps['revise']:.2f})")

    def lend(self, stage: str, margin: float = 0.10) -> None:
        """Before an early stage, the revision pool lends it everything above two whole revision passes (plus a
        margin): fixed stage caps otherwise starve a stage while rolled-over money sits idle (the first live lean
        run stopped at the cold opens with $1.88 parked in revision). What the stage leaves unspent rolls back."""
        caps = getattr(self.ledger, "caps", None)
        if not isinstance(caps, dict) or stage not in caps or "revise" not in caps or not hasattr(self.ledger, "remaining"):
            return
        spare = round(self.ledger.remaining("revise") - 2 * pass_estimate(self.lead) - margin, 4)
        if spare > 0.005:
            caps["revise"] = round(caps["revise"] - spare, 4)
            caps[stage] = round(caps[stage] + spare, 4)
            self.note(f"budget: revision lends ${spare:.2f} to {stage} (now ${caps[stage]:.2f}; revision keeps "
                      f"${self.ledger.remaining('revise'):.2f})")

    def reserve_revisions(self) -> None:
        """Before the draft is paid for, the money for two whole revision passes must be there: a draft nobody can
        revise is the committee's mistake again."""
        if not hasattr(self.ledger, "remaining") or "revise" not in getattr(self.ledger, "caps", {}):
            return
        need = 2 * pass_estimate(self.lead)
        have = self.ledger.remaining("revise")
        if have + 1e-9 < need:
            raise PipelineStop(BUDGET_EXHAUSTED, [f"revision money ${have:.2f} is short of two passes (${need:.2f}); "
                                                  "the draft was not paid for"], "draft")
        self.note(f"budget: ${have:.2f} reserved for revision (two passes need ${need:.2f})")

    # ------------------------------------------------------------ the one author

    def author_moments(self, mom: dict) -> AU.Moments:
        o: SequenceDraft = mom["open"]
        hook_sents = [x.vo.strip() for x in o.paragraphs[0].sentences if x.vo.strip()]
        return AU.Moments(hook=" ".join(hook_sents), hook_sentences=hook_sents,
                          cold_open="\n\n".join(" ".join(x.vo for x in p.sentences) for p in o.paragraphs),
                          midpoint=mom.get("midpoint", ""), ending=mom.get("ending", ""))

    def set_brief(self, mom: dict) -> None:
        self.hook_para = mom["open"].paragraphs[0]
        self.brief_text = AU.brief(self.arch, self.author_moments(mom), title=self.x.title,
                                   protagonist=self.x.protagonist, words=self.x.words, wpm=155,
                                   material=self.material, max_hedges=self.cfg.max_hedges,
                                   notes=send_back_notes(self.x), hook_locked=bool(self.protected))
        if self.contract is not None:
            self.brief_text += ("\n\n" + self.contract_block() + "\nThe locked hook and the cold open pay it; no "
                                "revision may move the promise terms or the thumbnail's picture out of the first "
                                f"{self.contract.payoff_by_s:g} seconds.")
        self.apre = self.prefix(self.arch) + "\n\n" + self.brief_text
        (self.out / "author_brief.md").write_text("# Author brief\n\n" + self.brief_text + "\n")

    def assemble(self, au: AuthorScript) -> DirectedScriptV4:
        a = self.arch
        return D.assemble(story_id=self.x.story_id, title=self.x.title, promise=a.promise, arch=a,
                          drafts=AU.to_drafts(au, a), series=self.x.series)

    def restore_hook(self, s: DirectedScriptV4) -> DirectedScriptV4:
        """The hook won two tournaments and is locked: if a pass rewrote it, code puts it back (the harm check then
        catches anything the swap breaks)."""
        if not self.protected or not s.sentences or not H.hook_missing(s, self.protected) or self.hook_para is None:
            return s
        drafts = D.to_drafts(s)
        drafts[0][1].paragraphs[0] = self.hook_para
        self.note("the locked hook was changed by the author; code restored it")
        return D.assemble(story_id=self.x.story_id, title=self.x.title, promise=self.arch.promise, arch=self.arch,
                          drafts=drafts, series=self.x.series)

    @staticmethod
    def real_hard(rep: C.Report) -> int:
        """Hard failures that still decide a pass: proxy checks (PROXY_CHECKS) never veto a revision."""
        return sum(1 for p in rep.hard if p.check not in PROXY_CHECKS)

    def harm(self, new: DirectedScriptV4, prev: DirectedScriptV4 | None, hard_new: int, hard_prev: int | None) -> H.Harm:
        return H.check(new, prev, protected=self.protected, word_range=self.x.words, max_hedges=self.cfg.max_hedges,
                       hard_new=hard_new, hard_prev=hard_prev, exemplar=EX.lift_guard_text(),
                       allow=self.fs.raw_facts + "\n" + self.fs.raw_verified,
                       contract=(lambda t: self.contract_problems(t)) if self.contract is not None else None)

    def stage_author_draft(self) -> DirectedScriptV4:
        out = self.ck.step(f"08_{self.akey()}author_draft_{self.tag(self.apre)}", AuthorScript,
                           lambda: AU.draft(self.client, self.lead, self.apre, agent="draft.author"))
        return self.restore_hook(self.assemble(out))

    def judge_read(self, s: DirectedScriptV4, p: int) -> dict:
        qualified = [j for j, r in self.qual.items() if r.qualified()] or list(self.judges)
        new = J.Candidate("new", "\n\n".join(" ".join(x.vo for x in q) for q in s.paragraphs()), self.lead_family)
        champ = J.Candidate("champion", self.x.champion, self.x.champion_family)
        return J.final_gate(self.client, new, champ, qualified, {j: self.weights.get(j, 1.0) for j in qualified},
                            need=self.mode.critic_reads, of=self.mode.critic_reads, stage=f"critic.p{p}")

    def critics(self, s: DirectedScriptV4, p: int, rep: C.Report) -> AU.Notes:
        """Notes only: no critic touches the prose."""
        # structural checks that only proxy for attention (open loops, plants, number cadence, scene labels, lint)
        # are advice: forcing them produced signposting that lost every head-to-head read
        hard = AU.notes_from_checks(rep, s)
        proxy = [x for x, pr in zip(hard, rep.hard) if pr.check in PROXY_CHECKS]
        # the flywheel's mined rules (78% held-out agreement with the judges) lead the SHOULD notes; the old proxy
        # checks (37% on judged pairs, anti-correlated) follow, so the notes limit cuts them first
        # then the story-shape advice (studio.story.shape: measured on the judged pairs, most predictive first),
        # then the old proxy checks
        n = AU.Notes(must=[x for x in hard if x not in proxy] + [AU.SPOKEN],
                     should=flywheel_notes(self.said(s), 4) + shape_notes(rep) + proxy[:6])
        try:
            au = self.ck.step(f"19_{self.akey()}audit_p{p}_{self.tag(self.said(s))}", W.Audit, lambda: W.audit(
                self.client, self.roles["auditor"], self.fs, s, agent=f"critic.audit.p{p}", max_hedges=self.cfg.max_hedges))
            n.must += AU.notes_from_audit(au, s)
        except BudgetExceeded as e:
            self.note(f"fact audit (pass {p}) skipped: {e}")
        if self.mode.tableread and p == 1:
            tr = self.stage_tableread(s)
            sh, kp = AU.notes_from_tableread(tr, s)
            n.should += sh
            n.keep += kp
        if self.mode.critic_reads and self.x.champion.strip() and self.qual:
            try:
                fg = self.stash(f"19_{self.akey()}judge_p{p}_{self.tag(self.said(s), self.x.champion)}",
                                lambda: self.judge_read(s, p))
                sh, kp = AU.notes_from_judge(fg)
                n.listener += sh
                n.keep += kp
            except BudgetExceeded as e:
                self.note(f"judge critic (pass {p}) skipped: {e}")
        return n

    def stage_revise(self, s: DirectedScriptV4) -> DirectedScriptV4:
        """Whole-script passes by the author from critics' notes; harm.check rejects any pass that regresses."""
        rep = self.checks(s)
        h0 = self.harm(s, None, self.real_hard(rep), None)
        self.passes.append({"pass": "draft", "accepted": True, "hard": len(rep.hard), **h0.metrics, "harm": h0.notes})
        carry, rejected, notes = list(h0.notes), [], None
        for p in range(1, self.mode.revisions + 1):
            if notes is None or not rejected:  # a rejected pass is retried on the same notes (no new critic spend)
                notes = self.critics(s, p, rep)
            notes.must = [f"your last pass was REJECTED by code: {x}" for x in rejected] + \
                         [f"standing problem: {x}" for x in carry] + [x for x in notes.must if not x.startswith(("your last", "standing"))]
            if notes.empty():
                self.note(f"revision: nothing left to fix before pass {p}")
                break
            (self.out / f"revision_notes_p{p}.md").write_text(f"# Notes for pass {p}\n\n" + notes.text() + "\n")
            try:
                out = self.ck.step(f"20_{self.akey()}rev_p{p}_{self.tag(self.said(s), notes.text())}", AuthorScript, lambda notes=notes: AU.revise(
                    self.client, self.lead, self.apre, s, notes, agent=f"revise.p{p}"))
            except BudgetExceeded as e:
                self.note(f"revision pass {p} not paid for: {e}")
                break
            s2 = self.restore_hook(self.assemble(out))
            rep2 = self.checks(s2)
            hm = self.harm(s2, s, self.real_hard(rep2), self.real_hard(rep))
            self.passes.append({"pass": p, "accepted": hm.ok, "hard": len(rep2.hard), **hm.metrics,
                                "harm": hm.problems or hm.notes, "addressed": out.notes_addressed[:20]})
            if hm.ok:
                self.note(f"revision pass {p} accepted: hard {len(rep.hard)} -> {len(rep2.hard)}, "
                          f"{hm.metrics['words']} words, {hm.metrics['hedges']} hedges")
                s, rep, carry, rejected = s2, rep2, list(hm.notes), []
            else:
                self.note(f"revision pass {p} REJECTED: {hm.problems}")
                rejected = list(hm.problems)
        return s

    def polish_round(self, k: int, s: DirectedScriptV4, rep: C.Report, fg: dict):
        """After a near-miss at the final gate: one whole-script pass from the gate's own verdicts (already paid
        for), led by what the judges agree on. When they consistently preferred the champion's opening, the
        locked hook is released for this pass. Then the fact gate and the final gate run again on the new text.
        Returns None when the pass is rejected by code or unaffordable (the gated script stands)."""
        lost, n = AU.judge_tally(fg)["hook"]
        unlock = bool(n) and lost / n >= 0.75
        notes = AU.Notes(listener=AU.consensus_notes(fg) + AU.notes_from_judge(fg)[0],
                         must=[p.line() for p in rep.hard if p.check not in PROXY_CHECKS] + [AU.SPOKEN],
                         should=flywheel_notes(self.said(s), 4) + shape_notes(rep), keep=AU.notes_from_judge(fg)[1])
        if unlock:
            notes.must.insert(0, f"HOOK: the judges preferred the champion's opening in {lost} of {n} reads. Rewrite "
                                 "the first paragraph: open on the single most surprising concrete fact, in a scene, "
                                 "in the fewest words; the title's promise still lands in the first twenty seconds.")
        (self.out / f"polish_notes_{k}.md").write_text(f"# Polish {k}\n\n" + notes.text() + "\n")
        saved = self.protected
        if unlock:
            self.protected = []
        try:
            out = self.ck.step(f"21_{self.akey()}polish_{k}_{self.tag(self.said(s), notes.text())}", AuthorScript,
                               lambda: AU.revise(self.client, self.lead, self.apre, s, notes, agent=f"revise.polish{k}",
                                                 hook_locked=not unlock))
        except BudgetExceeded as e:
            self.protected = saved
            self.note(f"polish {k} not paid for: {e}")
            return None
        s2 = self.restore_hook(self.assemble(out))
        rep2 = self.checks(s2)
        hm = self.harm(s2, s, self.real_hard(rep2), self.real_hard(rep))
        self.passes.append({"pass": f"polish{k}", "accepted": hm.ok, "hard": len(rep2.hard), **hm.metrics,
                            "harm": hm.problems or hm.notes, "addressed": out.notes_addressed[:20]})
        if not hm.ok:
            self.protected = saved
            self.note(f"polish {k} REJECTED: {hm.problems}")
            return None
        self.note(f"polish {k} accepted{' (hook rewritten)' if unlock else ''}: {hm.metrics['words']} words")
        if unlock:
            self.protected = [x.vo.strip() for x in s2.paragraphs()[0] if x.vo.strip()]
            self.hook_para = D.to_drafts(s2)[0][1].paragraphs[0]
        s2 = self.final_passes(s2, f"polish{k}", force_open=unlock)
        s2 = safe_display(W.autodirect(C.retime(s2), self.arch))
        pre_gate = self.tag(self.said(s2))
        s2, gate = self.stage_factgate(s2)
        s2 = self.ck.step(f"16_after_gate_{pre_gate}", DirectedScriptV4, lambda: s2)
        rep2 = self.checks(s2, directed=True)
        for x in gate.get("patch_harm", []):
            rep2.problems.append(C.Problem("harm", f"the fact patch made it worse: {x}"))
        try:
            fg2 = self.stage_final_gate(s2)
        except BudgetExceeded as e:
            fg2 = {"pass": False, "note": f"budget: {e}"}
        self.note(f"polish {k}: final gate {fg2.get('wins', 0)} of {fg2.get('valid', 0)} (was {fg.get('wins', 0)})")
        return s2, rep2, gate, fg2

    def stage_tableread(self, s: DirectedScriptV4) -> TR.TableRead | None:
        """The simulated audience as a critic: its worst windows and best lines become notes."""
        panel = self.roles["panel"][: self.mode.panel_families]
        cq = self.arch.central().question if self.arch.central() else self.arch.dramatic_question

        def run():
            return TR.read(self.client, s, panel, self.mode.personas, title=self.x.title, central_q=cq).to_dict()
        try:
            d = self.stash(f"11_{self.akey()}tableread_draft", run)
        except BudgetExceeded as e:
            self.note(f"table read skipped: {e}")
            return None
        tr = TR.TableRead(d["windows"], d["readers"], d["grid"], d["exits"], d.get("reads", {}), d.get("recall", {}))
        (self.out / "table_read.json").write_text(json.dumps(tr.to_dict(), indent=1))
        (self.out / "table_read_heatmap.svg").write_text(TR.heatmap_svg(tr))
        (self.out / "table_read.md").write_text(TR.heatmap_md(tr))
        return tr

    def stage_direct(self, s: DirectedScriptV4) -> DirectedScriptV4:
        def run():
            d, notes = W.direct(self.client, self.roles["director"], s, self.arch, agent="direct.chunk")
            for n in notes[:20]:
                self.note(f"direct: {n}")
            return d
        try:
            d = self.ck.step(f"14_direct_{self.tag(self.said(s))}", DirectedScriptV4, run)
        except BudgetExceeded as e:
            self.note(f"direction pass skipped (code defaults): {e}")
            d = W.autodirect(s.model_copy(deep=True), self.arch)
        if [x.vo for x in d.sentences] != [x.vo for x in s.sentences]:  # the director never changes the narration
            d = W.autodirect(s.model_copy(deep=True), self.arch)
        return safe_display(C.retime(d))

    def stage_factgate(self, s: DirectedScriptV4) -> tuple[DirectedScriptV4, dict]:
        """The fact gate checks the final narration; its fixes go in only through the deterministic patcher (cut, or
        substitute wording the fact sheet itself uses; never a hedge)."""
        if self.skip_factgate:
            return s, {"status": "SKIPPED", "blockers": [], "note": "--no-factgate"}
        sp, dp = D.plain_texts(s)
        # keyed by the text: studio.factcheck's own checkpoints are named, not keyed, so a polish round's new
        # script must not be gated on the first script's claims and verdicts
        gate_out = self.out / "factcheck" / self.tag(sp, dp)
        gate_out.mkdir(parents=True, exist_ok=True)
        try:
            rep = (self.gate_fn or run_factgate)(gate_out, sp, dp, self)
        except BudgetExceeded as e:
            return s, {"status": BUDGET_EXHAUSTED, "blockers": [], "incomplete": [str(e)]}
        edits, plog = fact_patch(rep.get("edits", []), self.fs)
        for x in plog:
            self.note(f"fact patch: {x}")
        rep["patch_log"] = plog
        if edits:
            before = s
            s = safe_display(W.autodirect(C.retime(map_back(s, edits)), self.arch))
            hm = self.harm(s, before, 0, None)
            rep["patch_harm"] = hm.problems
            for x in hm.problems:
                self.note(f"fact patch harm: {x}")
        return s, rep

    def stage_final_gate(self, s: DirectedScriptV4) -> dict:
        if not self.x.champion.strip():
            return {"pass": None, "note": "no champion given: the gate was not run"}
        qualified = [j for j, r in self.qual.items() if r.qualified()]
        if not qualified:
            return {"pass": False, "note": "no qualified judge: the gate cannot pass", "wins": 0, "valid": 0}
        new = J.Candidate("new", "\n\n".join(" ".join(x.vo for x in p) for p in s.paragraphs()), self.lead_family)
        champ = J.Candidate("champion", self.x.champion, self.x.champion_family)
        return self.stash(f"17_final_gate_{self.tag(new.text, champ.text)}", lambda: J.final_gate(self.client, new, champ, qualified,
                                                                {j: self.qual[j].weight for j in qualified}))

    # ------------------------------------------------------------ the run

    def run(self) -> Result:
        stage = "research"
        try:
            self.gate_carry("research", fs=self.fs)  # before anything is paid for
            stage = "rules"
            self.stage_rules()
            stage = "material"
            self.stage_material()
            self.roll("material")
            stage = "qualify"
            self.stage_qualify()
            self.roll("qualify")
            stage = "architect"
            self.lend("architect")
            self.stage_architect()
            self.roll("architect")
            stage = "moments"
            if not (self.judge_script and not self.polish):  # a saved script with no polish needs no brief
                self.lend("moments")
                mom = self.stage_moments()
                self.roll("moments")
                self.set_brief(mom)
            if self.judge_script:
                # judge a saved script as it stands: the earlier stages replay from checkpoints (for the design,
                # the brief and the judges); only the fact gate and the final gate are paid for (and, with
                # --rework, the open and ending splice passes)
                stage = "judge"
                s = self.assemble(AuthorScript.model_validate_json(Path(self.judge_script).read_text()))
                self.protected = []  # its own opening is what is being judged
                self.note(f"judging a saved script: {Path(self.judge_script).name} ({len(self.said(s).split())} words)")
                if self.rework:
                    stage = "rework"
                    self.hook_image, self.hook_beat_bar = "", None
                    s = self.final_passes(s, "rework")
            else:
                stage = "draft"
                self.reserve_revisions()
                s = self.stage_author_draft()
                self.gate_carry("draft", text=" ".join(x.vo for x in s.sentences))
                self.roll("draft")
                stage = "revise"
                s = self.stage_revise(s)
                self.roll("tableread")
                stage = "splice"
                s = self.final_passes(s, "final")
            stage = "direct"
            s = self.stage_direct(s) if self.mode.director else safe_display(W.autodirect(C.retime(s), self.arch))
            stage = "factcheck"
            pre_gate = self.tag(self.said(s))
            s, gate = self.stage_factgate(s)
            s = self.ck.step(f"16_after_gate_{pre_gate}", DirectedScriptV4, lambda: s)
            rep = self.checks(s, directed=True)
            for x in gate.get("patch_harm", []):
                rep.problems.append(C.Problem("harm", f"the fact patch made it worse: {x}"))
            self.gate_carry("final", text=" ".join(x.vo for x in s.sentences))
            stage = "judge"
            try:
                fg = self.stage_final_gate(s)
            except BudgetExceeded as e:
                fg = {"pass": False, "note": f"budget: {e}"}
            for k in range(1, self.polish + 1):
                if fg.get("pass") is not False or not fg.get("verdicts"):
                    break
                stage = "polish"
                polished = self.polish_round(k, s, rep, fg)
                if polished is None:
                    break
                s, rep, gate, fg = polished
            return self.finish(s, rep, gate, fg)
        except PipelineStop as e:
            return Result(e.status, e.reasons, e.stage)
        except BudgetExceeded as e:
            return Result(BUDGET_EXHAUSTED, [str(e)], stage)

    def finish(self, s: DirectedScriptV4, rep: C.Report, gate: dict, fg: dict) -> Result:
        write_outputs(self.out, s, rep, gate, fg, self)
        if self.contract is not None:
            self.contract_report(s)
        reasons = []
        real = [p for p in rep.hard if p.check not in PROXY_CHECKS]
        if real:
            reasons.append(f"{len(real)} hard check failures remain (check_report.md): "
                           + "; ".join(sorted({p.check for p in real})))
        # proxy checks (loops, plants, numbers, lint...) disagree with the judges more often than they agree (the
        # flywheel's judged pairs): they are advice in the report, never the reason a finished script fails
        gst = gate.get("status", "")
        if gst not in ("LOCKED", "SKIPPED"):
            reasons += [f"fact gate {gst}: {b}" for b in (gate.get("blockers") or [])[:6]] or [f"fact gate {gst}"]
        if fg.get("pass") is False:
            reasons.append(f"did not beat the champion: {fg.get('wins', 0)} of {fg.get('valid', 0)} ({fg.get('note', '')})")
        if not reasons:
            status = LOCKED
            update_champion(self.x.story_id, self.out / "final.txt", fg, self.champions)
        elif gst == "BLOCKED" and not real and fg.get("pass") is not False:
            status = BLOCKED
        elif gst == BUDGET_EXHAUSTED:
            status = BUDGET_EXHAUSTED
        else:
            status = NEEDS_REPAIR
        return Result(status, reasons, "final", s, rep, {"fact_gate": gate, "final_gate": fg})


# ---------------------------------------------------------------- helpers outside the class

def send_back_notes(x: StoryInputs) -> list[str]:
    """The send-back's notes: StoryInputs.notes, plus the lines studio.run.story_v4 appends to the brief under
    "EDITOR NOTES" (they used to reach only the miner, never the author)."""
    out = list(x.notes)
    if "EDITOR NOTES" in (x.brief or ""):
        tail = x.brief.split("EDITOR NOTES", 1)[1].split("\n", 1)[1] if "\n" in x.brief.split("EDITOR NOTES", 1)[1] else ""
        out += [ln.strip()[2:].strip() for ln in tail.splitlines() if ln.strip().startswith("- ")]
    return list(dict.fromkeys(n for n in out if n))


def shape_notes(rep: C.Report, limit: int = 6) -> list[str]:
    """The story-shape advice (checks.check_shape) as SHOULD notes, in the order check_shape ranked them."""
    return [f"SHAPE {p.msg}" for p in rep.problems if p.check == "shape"][:limit]


def flywheel_notes(text: str, limit: int = 4) -> list[str]:
    """Free craft notes from studio.flywheel's judge-mined rules; none if the flywheel cannot load."""
    try:
        from ..flywheel import notes_for
        return list(notes_for(text, limit=limit))[:limit]
    except Exception as e:  # noqa: BLE001 - free advice is never worth a failed run
        log.warning("flywheel notes unavailable: %s", str(e)[:160])
        return []


def champion_open(text: str, target_words: float) -> str:
    """The champion's opening paragraphs, cut at a paragraph boundary near the length of our cold opens."""
    out, n = [], 0
    for p in [p.strip() for p in re.split(r"\n\s*\n", text or "") if p.strip()]:
        out.append(p)
        n += len(p.split())
        if n >= 0.85 * target_words:
            break
    return "\n\n".join(out)


def bar_score(votes: list[dict], cid: str, bar: str = "BAR") -> int:
    """`cid`'s head-to-head record against the bar: reads won minus reads lost."""
    vs = [v for v in votes if {v.get("a"), v.get("b")} == {cid, bar}]
    return sum(v.get("winner") == cid for v in vs) - sum(v.get("winner") == bar for v in vs)


def bar_beaten(votes: list[dict], cid: str, bar: str = "BAR") -> bool:
    """`cid` beat the bar head to head: more of their direct reads went to it than to the bar (a tie is a loss)."""
    w = sum(1 for v in votes if {v.get("a"), v.get("b")} == {cid, bar} and v.get("winner") == cid)
    lo = sum(1 for v in votes if {v.get("a"), v.get("b")} == {cid, bar} and v.get("winner") == bar)
    return w > lo


def gold_subset(gold: list[J.GoldPair]) -> list[J.GoldPair]:
    """A stratified slice that still covers every failure mode once: one degraded twin per mode (rotating the
    seed passage), every history pair, every owner/retention pair. ~11 pairs instead of 27."""
    out, seen, k = [], set(), 0
    for g in gold:
        if g.mode in ("history", "owner", "retention"):
            out.append(g)
            continue
        if g.mode in seen:
            continue
        seeds = sorted({x.id.split(".")[0] for x in gold if x.mode == g.mode})
        want = seeds[k % len(seeds)] if seeds else ""
        pick = next((x for x in gold if x.mode == g.mode and x.id.split(".")[0] == want), g)
        out.append(pick)
        seen.add(g.mode)
        k += 1
    return out


def safe_display(s: DirectedScriptV4) -> DirectedScriptV4:
    """The display twin must split into exactly one sentence per spoken sentence (the fact gate's ScriptPair
    asserts parity), and keep its words aligned; otherwise it falls back to the spoken text."""
    from ..script_engine import pairs as P
    for x in s.sentences:
        d = (x.display or "").strip()
        if not d or len(T.sentences(d)) != 1 or len(T.sentences(x.vo)) != 1 or not P.aligned(x.vo, d, 0.45):
            x.display = x.vo
    return s


def map_back(s: DirectedScriptV4, edits: list[dict]) -> DirectedScriptV4:
    """The fact gate's edits onto the directed script. The gate splits narration with its own splitter (it keeps a
    closing quote and the next sentence together, for one), so its indices are not ours: each edit is located by
    its spoken_before text, as a run of one or more of our sentences nearest the gate's index. An edit whose text
    is not found is skipped."""
    out = s.model_copy(deep=True)
    vos = [_norm_text(x.vo) for x in out.sentences]
    todo = []
    for e in edits:
        if not e.get("applied"):
            continue
        span = _locate(vos, _norm_text(e.get("spoken_before", "")), e.get("sentence", 0))
        if span is None:
            continue
        i, n = span
        todo.append(SentenceEdit(i=i, vo=e.get("spoken_after", ""), why=e.get("why", "")))
        todo += [SentenceEdit(i=k, vo="", why="merged into the fact gate's edit") for k in range(i + 1, i + n)]
    seen, uniq = set(), []
    for t in todo:
        if t.i not in seen:
            seen.add(t.i)
            uniq.append(t)
    out, _ = W.apply_edits(out, SentenceEdits(edits=uniq))
    return out


def fact_patch(edits: list[dict], fs: FactSheet) -> tuple[list[dict], list[str]]:
    """The only prose change after the author's last pass. An applied gate edit goes in as:
    - a CUT (spoken_after empty): as is;
    - a SUBSTITUTION: only if it adds no hedge and every content word it adds is wording the fact sheet itself
      uses (verified wording); otherwise the sentence is cut instead, because an unsupported claim is safer gone
      than hedged."""
    facts_words = set(re.findall(r"[a-z][a-z'-]*", (fs.raw_facts + "\n" + fs.raw_verified + "\n" + fs.raw_fixes).lower()))
    out, log_ = [], []
    for e in edits:
        if not e.get("applied"):
            continue
        before, after = e.get("spoken_before", ""), e.get("spoken_after", "")
        e = dict(e)
        if after.strip():
            added = sorted(set(K.content_words(after)) - set(K.content_words(before)))
            unverified = [w for w in added if w.lower() not in facts_words]
            if len(K.HEDGE.findall(after)) > len(K.HEDGE.findall(before)):
                log_.append(f"cut instead of hedging: \"{before[:70]}\"")
                e["spoken_after"] = ""
            elif unverified:
                log_.append(f"cut instead of new wording {unverified[:5]}: \"{before[:70]}\"")
                e["spoken_after"] = ""
            else:
                log_.append(f"substituted: \"{before[:50]}\" -> \"{after[:50]}\"")
        else:
            log_.append(f"cut: \"{before[:70]}\"")
        out.append(e)
    return out, log_


def _norm_text(t: str) -> str:
    return " ".join(re.sub(r"[\u201c\u201d]", '"', t or "").split()).lower()


def _locate(vos: list[str], before: str, hint: int) -> tuple[int, int] | None:
    """(start, length) of the run of sentences whose joined text is `before`, the one nearest `hint`."""
    if not before:
        return None
    hits = []
    for i in range(len(vos)):
        acc = ""
        for n in range(1, 6):
            if i + n > len(vos):
                break
            acc = (acc + " " + vos[i + n - 1]).strip()
            if acc == before:
                hits.append((abs(i - hint), i, n))
                break
            if not before.startswith(acc):
                break
    return min(hits)[1:] if hits else None


def run_factgate(gate_out: Path, sp: str, dp: str, eng: StoryEngine) -> dict:
    """studio.factcheck's FactGate on the final narration, sharing the engine's ledger (stage 'factcheck')."""
    from ..factcheck.gate import FactGate, GateConfig
    from ..script_engine.runtime import make_llm, make_search
    roles = eng.roles.factcheck_roles()
    llm = make_llm(eng.ledger, gate_out)
    search = make_search(eng.ledger, roles, gate_out, llm)
    facts_text = eng.fs.raw_facts + ("\n\n## FACT-CHECK REPORT\n" + eng.fs.raw_verified if eng.fs.raw_verified else "")
    rep = FactGate(llm, search, roles, eng.ledger, gate_out, GateConfig()).run(sp, dp, facts_text, eng.fs.facts_json())
    fin = gate_out / "final.txt"
    fdp = gate_out / "final_display.txt"
    return {"status": rep.status, "blockers": rep.blockers, "incomplete": rep.incomplete, "counts": rep.counts,
            "edits": rep.edits, "notes": rep.notes, "refused_hosts": rep.refused_hosts,
            "final_spoken": fin.read_text() if fin.exists() else sp, "final_display": fdp.read_text() if fdp.exists() else dp}


def update_champion(story_id: str, path: Path, fg: dict, registry: Path = CHAMPIONS) -> None:
    store = json.loads(registry.read_text()) if registry.exists() else {}
    store[story_id] = {"path": str(path), "beat_previous": f"{fg.get('wins')}/{fg.get('valid')}"}
    registry.parent.mkdir(parents=True, exist_ok=True)
    registry.write_text(json.dumps(store, indent=1))


def champion_for(story_id: str, default: Path | None) -> Path | None:
    store = json.loads(CHAMPIONS.read_text()) if CHAMPIONS.exists() else {}
    p = store.get(story_id, {}).get("path")
    return Path(p) if p and Path(p).exists() else default


def write_outputs(out: Path, s: DirectedScriptV4, rep: C.Report, gate: dict, fg: dict, eng: StoryEngine) -> None:
    out.mkdir(parents=True, exist_ok=True)
    (out / "directed_script.json").write_text(s.model_dump_json(indent=1, by_alias=True))
    (out / "shooting_script.md").write_text(D.shooting_script_md(s))
    sp, dp = D.plain_texts(s)
    (out / "final.txt").write_text(sp + "\n")
    (out / "final_display.txt").write_text(dp + "\n")
    (out / "tts.txt").write_text(D.tts_text(s))
    op = D.excerpt(s, 90.0)
    (out / "opening_90s.txt").write_text(D.plain_texts(op)[0] + "\n")
    (out / "opening_90s_tts.txt").write_text(D.tts_text(op))
    (out / "check_report.md").write_text(rep.markdown())
    (out / "check_report.json").write_text(json.dumps({"ok": rep.ok, "summary": rep.summary(), "metrics": rep.metrics,
                                                       "problems": [p.__dict__ for p in rep.problems]}, indent=1, default=str))
    (out / "tournament_log.json").write_text(json.dumps(eng.tourneys, indent=1, default=str))
    L = ["# Tournament log", "", "Pairwise only, both orders, judges never of a candidate's family; Bradley-Terry "
         "strengths (weighted by judge accuracy) with standard errors.", ""]
    for name, t in eng.tourneys.items():
        L += [f"## {name}", "", f"Votes: {t['n_votes']}. {' '.join(t['log'])}", "",
              "| rank | candidate | strength | se | text (start) |", "|---|---|---|---|---|"]
        for k, cid in enumerate(t["ranking"]):
            txt = t["candidates"].get(cid, "").replace("\n", " ").replace("|", "/")[:160]
            L.append(f"| {k + 1} | {cid} | {t['strengths'].get(cid, 0):.2f} | {t['se'].get(cid, 0):.2f} | {txt} |")
        L.append("")
    (out / "tournament_log.md").write_text("\n".join(L))
    (out / "final_gate.json").write_text(json.dumps(fg, indent=1, default=str))
    G = ["# Final gate: the new script vs the current champion", ""]
    if fg.get("pass") is None:
        G.append(fg.get("note", ""))
    else:
        G += [f"**{'PASS' if fg.get('pass') else 'FAIL'}**: the new script won {fg.get('wins', 0)} of {fg.get('valid', 0)} "
              f"verdicts (need {fg.get('need', '6/8')}; ties count against it). {fg.get('note', '')}", "",
              "| judge | order | overall | hook | held | character | ending | first exit (new) | why |",
              "|---|---|---|---|---|---|---|---|---|"]
        for v in fg.get("verdicts", []):
            if "error" in v:
                G.append(f"| {v['judge']} | {v.get('tag')} | error: {v['error'][:60]} |||||||")
                continue
            G.append(f"| {v['judge']} | {v['order']} | {v['overall']} | {v['hook']} | {v['held']} | {v['character']} | "
                     f"{v['ending']} | {v['first_exit_new'][:80]} | {v['why'][:120]} |")
        pj = fg.get("per_judge") or {}
        if pj:
            G += ["", "Per judge (a both-orders pair whose two reads disagree was reading position, not the scripts):", ""]
            G += [f"- {j}: new {d['new']}, champion {d['champion']}, tie {d['tie']}; {d['consistent_pairs']} of "
                  f"{d['pairs']} both-orders pairs agreed" for j, d in pj.items()]
    (out / "final_gate.md").write_text("\n".join(G) + "\n")
    (out / "fact_gate.json").write_text(json.dumps({k: v for k, v in gate.items() if not k.startswith("final_")}, indent=1, default=str))
    (out / "run_log.md").write_text("# Run log\n\n" + "\n".join(f"- {x}" for x in eng.log) + "\n")
    R = ["# Revision log", "", "One author, whole-script passes from critics' notes. A pass that regresses (duplicate or "
         "dangling lines, a changed hook, hedges or length past the budget, more hard-check problems) is rejected by "
         "code (harm.py).", "", "| pass | accepted | hard | words | hedges | harm / standing issues |", "|---|---|---|---|---|---|"]
    for p in eng.passes:
        R.append(f"| {p['pass']} | {'yes' if p['accepted'] else 'REJECTED'} | {p.get('hard')} | {p.get('words')} | "
                 f"{p.get('hedges')} | {'; '.join(p.get('harm', []))[:300].replace('|', '/')} |")
    for p in eng.passes:
        if p.get("addressed"):
            R += ["", f"## Pass {p['pass']}: what the author says it did", ""] + [f"- {x}" for x in p["addressed"]]
    (out / "revision_log.md").write_text("\n".join(R) + "\n")
    (out / "spend.json").write_text(json.dumps(eng.ledger.summary(), indent=1))
