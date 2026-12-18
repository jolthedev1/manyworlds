"""StoryEngine: the v4 run, stage by stage, every step checkpointed (a restarted container resumes for free).

    rules      hard fact rules compiled from the fact check (cheap model, code-validated regexes)
    material   S1 story mining + carry-through gate (the protagonist has story in the record, or back to angle)
    qualify    judges read the gold set; only qualified judges vote, weighted by accuracy (cached per model)
    architect  S2 N competing designs under different entry points, code-validated, repaired, tournament
    moments    S3 hooks (3 writers, verbalized sampling) -> Swiss; cold opens -> round robin; midpoints, endings
    draft      S4 sequence by sequence, self-labelled; variants from another family judged pairwise; local checks
    repair     S7 hard checks -> targeted sentence edits (kept only when the hard-problem count falls)
    tableread  S5 personas x families, 15 s windows, no lookahead; worst windows rewritten 3 ways, picked pairwise
    punch      S6 punch-up (kept only if checks do not get worse)
    direct     S10 display twin, visual engine, audio, delivery per sentence; deterministic visual fixes
    audit      fact discipline: another family reads the script against the hard rules; fixes applied
    factcheck  studio.factcheck's gate on the final narration (own subdir); its fixes mapped back by sentence
    judge      the final gate: beat the CURRENT CHAMPION 6 of 8 with qualified judges, both orders

Each boundary re-checks protagonist / angle carry-through. The run ends with exactly one status (LOCKED,
NEEDS_REPAIR, BLOCKED, BUDGET_EXHAUSTED) and writes every artifact listed in docs/STORY_ENGINE.md.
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
from . import checks as C
from . import craft as CR
from . import directed as D
from . import judging as J
from . import tableread as TR
from . import writing as W
from . import textkit as K
from .facts import FactSheet, check_rules, compile_rules
from .models import MODES, Mode, StoryRoles, family
from .schemas import (Architecture, DirectedScriptV4, RuleList, SentenceEdit, SentenceEdits, SequenceDraft,
                      StoryMaterial)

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


@dataclass
class Result:
    status: str
    reasons: list[str]
    stage: str
    script: DirectedScriptV4 | None = None
    report: C.Report | None = None
    extra: dict = field(default_factory=dict)


class StoryEngine:
    def __init__(self, client, inputs: StoryInputs, out: Path, *, mode: str | Mode = "full", roles: StoryRoles | None = None,
                 ledger=None, gate: Callable[..., dict] | None = None, qualify_force: bool = False,
                 gold_subset: bool = True, skip_factgate: bool = False, qual_cache: Path | None = None,
                 champions: Path | None = None):
        self.client, self.x, self.out = client, inputs, Path(out)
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
        self.weights: dict[str, float] = {}
        self.judges: list[str] = []
        self.qual: dict[str, J.JudgeRecord] = {}
        self.gold: list[J.GoldPair] = []
        self.cfg = C.CheckConfig(story_id=self._story_key(), words=inputs.words, directed=False)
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
                kind: str = "swiss") -> list[str]:
        """A checkpointed tournament; on a spent budget it ranks on the votes it has (or keeps the input order)."""
        if len(cands) <= 1:
            return [c.id for c in cands]

        def run():
            p = self.panel(stage, set())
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
        d = self.stash(f"t_{self.akey()}{name}", run)
        self.tourneys[name] = {k: d[k] for k in ("ranking", "strengths", "se", "log")} | {"n_votes": len(d.get("votes", [])),
                                                                                         "candidates": {c.id: c.text[:400] for c in cands}}
        return d["ranking"]

    def akey(self) -> str:
        """Checkpoints after the design is chosen are keyed to it: a different winner never reuses another
        design's moments or sequences."""
        return f"{self.arch_entry}_" if self.arch_entry else ""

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
        rl = self.ck.step("01_rules", RuleList,
                          lambda: check_rules(compile_rules(self.client, self.roles["miner"], self.fs)))
        self.fs.rules = rl.rules
        self.note(f"rules: {len(rl.rules)} hard fact rules, {sum(len(r.forbidden) for r in rl.rules)} regexes")

    def stage_material(self) -> None:
        self.gate_carry("research", fs=self.fs)
        m = self.ck.step("02_material", StoryMaterial, lambda: A.mine(
            self.client, self.roles["miner"], self.fs, title=self.x.title, brief=self.x.brief, protagonist=self.x.protagonist))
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
                    past=self._past())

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
                a = A.design(self.client, self.lead, e, pre, self.ctx(), agent=f"architect.e{k + 1}.{e}")
                for r in range(2):
                    probs = A.problems(a, self.fs, words=self.x.words, wpm=155, protagonist=self.x.protagonist)
                    if not probs:
                        break
                    self.note(f"design {e} round {r}: {len(probs)} problems: {probs[:4]}")
                    a = A.repair(self.client, self.roles["lead_fallback"] or self.lead, a, probs, pre, self.ctx(),
                                 agent=f"architect.e{k + 1}.{e}.fix{r + 1}")
                return a
            try:
                designs[e] = self.ck.step(f"03_arch_{e}", Architecture, one)
            except BudgetExceeded as ex:
                self.note(f"architecture {e} skipped: {ex}")
        if not designs:
            raise PipelineStop(BUDGET_EXHAUSTED, ["no architecture could be designed within the budget"], "architect")
        probs = {e: A.problems(a, self.fs, words=self.x.words, wpm=155, protagonist=self.x.protagonist) for e, a in designs.items()}
        ok = {e: a for e, a in designs.items() if not [p for p in probs[e] if "carry" in p or "protagonist is" in p]}
        if not ok:
            self.gate_carry("architecture", arch=next(iter(designs.values())))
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
                    agent=f"moments.hooks.{family(w)}"))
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
                cands.append(J.Candidate(f"H.{family(w)}.{k}", h.text, family(w), {"lens": h.lens, "p": h.probability}))
        if not cands:
            raise PipelineStop(NEEDS_REPAIR, ["no hook survived the code checks"], "moments")
        ranking = self.tourney("hooks", "moments", cands, CR.HOOK_CRITERION.format(title=self.x.title))
        by = {c.id: c for c in cands}
        top = [by[i] for i in ranking[:2]]
        # --- cold opens: the lead expands the top hooks
        opens: dict[str, SequenceDraft] = {}
        per = max(1, m.cold_opens // len(top))
        for h in top:
            for k in range(per):
                oid = f"O.{h.id}.{k}"
                try:
                    d = self.ck.step(f"05_{self.akey()}open_{oid}", SequenceDraft, lambda h=h, oid=oid: W.cold_open(
                        self.client, self.lead, pre, h.text, title=self.x.title, arch=a, agent=f"moments.open.{oid}"))
                except BudgetExceeded as e:
                    self.note(f"cold open {oid} skipped: {e}")
                    continue
                opens[oid] = d
        if not opens:
            raise PipelineStop(BUDGET_EXHAUSTED, ["no cold open could be written within the budget"], "moments")
        probs = {o: W.open_problems(d, a, self.fs) for o, d in opens.items()}
        for o, p in probs.items():
            if p:
                self.note(f"cold open {o}: {p}")
        fewest = min(len(p) for p in probs.values())
        keep = {o: d for o, d in opens.items() if len(probs[o]) <= fewest + 1}
        oc = [J.Candidate(o, "\n\n".join(" ".join(s.vo for s in p.sentences) for p in d.paragraphs), self.lead_family)
              for o, d in keep.items()]
        r = self.tourney("cold_open", "moments", oc, CR.OPEN_CRITERION.format(title=self.x.title), kind="rr")
        locked_open = keep[r[0]]
        # --- midpoint and ending passages (the lead writes N versions; the judges pick)
        mid = self._passage_moment("midpoint", CR.MIDPOINT_KINDS, m.midpoints, f"midpoint turn around 50%: {a.midpoint}", pre)
        end = self._passage_moment("ending", CR.ENDING_KINDS, m.endings,
                                   f"final minute: answer the central question in one line, then the final image "
                                   f"({a.ending_image}) and the series hook ({a.series_hook})", pre)
        # the hook paragraph won two tournaments: craft repairs may not touch it (only the fact audit may)
        self.protected = [x.vo.strip() for x in locked_open.paragraphs[0].sentences if x.vo.strip()]
        return {"open": locked_open, "open_id": r[0], "hook": by[ranking[0]].text, "midpoint": mid, "ending": end}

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

    def stage_draft(self, mom: dict) -> DirectedScriptV4:
        a = self.arch
        pre = self.prefix(a)
        drafts: list[tuple[str, SequenceDraft]] = []
        mid_k = min(range(len(a.sequences)), key=lambda k: abs((a.sequences[k].start_s + a.sequences[k].end_s) / 2 -
                                                                a.sequences[-1].end_s / 2))
        for k, q in enumerate(a.sequences):
            so_far = D.assemble(story_id=self.x.story_id, title=self.x.title, promise=a.promise, arch=a, drafts=drafts) \
                if drafts else None
            locked = mom["open"] if k == 0 else None
            req = ""
            if k == mid_k and mom.get("midpoint"):
                req = ("THE MIDPOINT TURN for this sequence was chosen in a tournament; build the sequence to arrive at "
                       "it and use its best lines (adapt them to fit):\n" + mom["midpoint"])
            if k == len(a.sequences) - 1 and mom.get("ending"):
                req = ("THE ENDING was chosen in a tournament; land the sequence on it, using its best lines (adapt "
                       "them to fit what came before):\n" + mom["ending"])
            writers = [self.lead]
            if self.mode.seq_variants > 1 and self.roles["diversity"]:
                writers.append(self.roles["diversity"][k % len(self.roles["diversity"])])
            variants: dict[str, SequenceDraft] = {}
            for w in writers:
                vid = f"{q.id}.{family(w)}"
                try:
                    variants[vid] = self.ck.step(f"07_{self.akey()}seq_{vid}", SequenceDraft, lambda w=w: W.draft_sequence(
                        self.client, w, pre, a, k, so_far=so_far, locked=locked, required=req, wpm=155,
                        agent=f"draft.{q.id}.{family(w)}"))
                except BudgetExceeded as e:
                    self.note(f"sequence {vid} skipped: {e}")
                except Exception as e:  # noqa: BLE001
                    if w == self.lead:
                        raise
                    self.note(f"sequence variant {vid} failed: {str(e)[:160]}")
            if not variants:
                raise PipelineStop(BUDGET_EXHAUSTED, [f"sequence {q.id} could not be drafted within the budget"], "draft")
            # the pick is a checkpoint: later sequences were written after it, so it must never change on resume
            chosen = self.stash(f"07_{self.akey()}pick_{q.id}", lambda: self._pick_sequence(q.id, variants, drafts, locked))
            if chosen not in variants:
                chosen = next(iter(variants))
            seq = variants[chosen]
            if locked is not None:
                seq = SequenceDraft(paragraphs=locked.paragraphs + seq.paragraphs, value_shift=seq.value_shift, notes=seq.notes)
            drafts.append((q.id, seq))
        s = D.assemble(story_id=self.x.story_id, title=self.x.title, promise=a.promise, arch=a, drafts=drafts,
                       series=self.x.series)
        return s

    def _pick_sequence(self, qid: str, variants: dict[str, SequenceDraft], drafts, locked) -> str:
        if len(variants) == 1:
            return next(iter(variants))
        a = self.arch
        hard = {}
        for vid, v in variants.items():
            full = drafts + [(qid, SequenceDraft(paragraphs=(locked.paragraphs if locked else []) + v.paragraphs, value_shift=""))]
            s = D.assemble(story_id=self.x.story_id, title=self.x.title, promise=a.promise, arch=a, drafts=full)
            seq_ids = {x.id for x in s.sentences if x.sequence == qid}
            hard[vid] = sum(1 for p in self.checks(s).hard if p.sid in seq_ids)
        best_hard = min(hard.values())
        ok = [v for v in variants if hard[v] <= best_hard + 2]
        self.note(f"{qid} variants hard problems: {hard}")
        if len(ok) == 1:
            return ok[0]
        ctx_s = D.assemble(story_id=self.x.story_id, title=self.x.title, promise=a.promise, arch=a, drafts=drafts) if drafts else None
        context = "THE SCRIPT SO FAR (last part):\n" + (" ".join(x.vo for x in ctx_s.sentences[-25:]) if ctx_s else "(start)")
        cands = [J.Candidate(v, "\n\n".join(" ".join(s.vo for s in p.sentences) for p in variants[v].paragraphs),
                             v.split(".", 1)[1]) for v in ok]
        r = self.tourney(f"seq_{qid}", "draft", cands, CR.SEQUENCE_CRITERION, context=context, kind="rr")
        return r[0]

    def repair_loop(self, s: DirectedScriptV4, *, tag: str, rounds: int = 3, directed: bool = False,
                    protect: list[str] | None = None) -> DirectedScriptV4:
        pre = self.prefix(self.arch)
        rep = self.checks(s, directed=directed)
        for r in range(rounds):
            if not rep.hard:
                break
            name = f"10_{tag}_r{r + 1}"
            try:
                ed = self.ck.step(name, SentenceEdits, lambda rep=rep, s=s: W.repair(
                    self.client, self.lead, pre, s, rep.feedback(), agent=f"repair.{tag}.r{r + 1}", protect=protect or []))
            except BudgetExceeded as e:
                self.note(f"repair {tag} stopped: {e}")
                break
            s2, lg = W.apply_edits(s, ed, protect=protect)
            rep2 = self.checks(s2, directed=directed)
            self.note(f"repair {tag} r{r + 1}: hard {len(rep.hard)} -> {len(rep2.hard)} ({len(ed.edits)} edits)")
            if len(rep2.hard) < len(rep.hard):
                s, rep = s2, rep2
            else:
                break
        return s

    def stage_tableread(self, s: DirectedScriptV4) -> tuple[DirectedScriptV4, TR.TableRead | None]:
        panel = self.roles["panel"][: self.mode.panel_families]
        cq = self.arch.central().question if self.arch.central() else self.arch.dramatic_question

        def run():
            return TR.read(self.client, s, panel, self.mode.personas, title=self.x.title, central_q=cq).to_dict()
        try:
            d = self.stash("11_tableread", run)
        except BudgetExceeded as e:
            self.note(f"table read skipped: {e}")
            return s, None
        tr = TR.TableRead(d["windows"], d["readers"], d["grid"], d["exits"], d.get("reads", {}), d.get("recall", {}))
        (self.out / "table_read.json").write_text(json.dumps(tr.to_dict(), indent=1))
        (self.out / "table_read_heatmap.svg").write_text(TR.heatmap_svg(tr))
        (self.out / "table_read.md").write_text(TR.heatmap_md(tr))
        # --- window repair: worst windows, 3 rewrites each, pairwise against the original, kept only if checks hold
        pre = self.prefix(self.arch)
        best_lines = tr.best_lines(6)
        worst = tr.worst(self.mode.repair_windows)
        for k in sorted(worst, key=lambda k: -tr.windows[k]["start"]):  # back to front: indices stay valid
            w = tr.windows[k]
            a_, b_ = w["start"], w["end"]
            if b_ > len(s.sentences) or s.sentences[a_].vo not in w["text"]:
                continue
            why = "; ".join(sorted({e for g in tr.exits.values() for e in [g[k]] if e})) or "attention dipped"
            conf = [r[k].get("confusion", "") for r in tr.reads.values() if k < len(r) and r[k] and r[k].get("confusion")]
            if conf:
                why += "; lost on: " + " / ".join(conf[:3])
            try:
                wr = self.ck.step(f"12_win{k:02d}", W.WindowRewrite, lambda: W.window_rewrites(
                    self.client, self.lead, pre, s, a_, b_, agent=f"repair.win{k:02d}", why=why, protect=best_lines + self.protected))
            except BudgetExceeded as e:
                self.note(f"window repair stopped: {e}")
                break
            orig_ev = W.events_of(s.sentences[a_:b_])
            options = {}
            for j, opt in enumerate(wr.options[:3]):
                s2 = W.splice(s, a_, b_, opt, self.arch)
                new_ev = W.events_of(s2.sentences[a_:a_ + (len(s2.sentences) - len(s.sentences)) + (b_ - a_)])
                if new_ev != orig_ev:
                    self.note(f"window {k} option {j}: events changed {sorted(orig_ev ^ new_ev)}; dropped")
                    continue
                if len(self.checks(s2).hard) > len(self.checks(s).hard):
                    self.note(f"window {k} option {j}: hard checks got worse; dropped")
                    continue
                options[f"W{k}.{j}"] = (s2, " ".join(x.vo for x in s2.sentences[a_:a_ + (len(s2.sentences) - len(s.sentences)) + (b_ - a_)]))
            if not options:
                continue
            before = " ".join(x.vo for x in s.sentences[max(0, a_ - 6):a_])
            after = " ".join(x.vo for x in s.sentences[b_:b_ + 6])
            cands = [J.Candidate(f"W{k}.orig", w["text"], self.lead_family)] + \
                    [J.Candidate(i, t, self.lead_family) for i, (_, t) in options.items()]
            r = self.tourney(f"window{k:02d}", "repair", cands, CR.WINDOW_CRITERION,
                             context=f"BEFORE: ...{before}\nAFTER: {after}...", kind="rr")
            if r[0] != f"W{k}.orig":
                s = options[r[0]][0]
                self.note(f"window {k} ({T.mmss(w['t0'])}): rewrite {r[0]} beat the original")
            else:
                self.note(f"window {k}: the original held")
        return s, tr

    def stage_punch(self, s: DirectedScriptV4, tr: TR.TableRead | None) -> DirectedScriptV4:
        if not self.mode.punch_up:
            return s
        notes = ""
        if tr:
            m = tr.mean()
            notes = "; ".join(f"{T.mmss(tr.windows[k]['t0'])} mean {m[k]}" for k in tr.worst(6))
        protect = (tr.best_lines(6) if tr else []) + self.protected
        try:
            ed = self.ck.step("13_punch", SentenceEdits, lambda: W.punch_up(
                self.client, self.lead, self.prefix(self.arch), s, agent="repair.punch", protect=protect, notes=notes))
        except BudgetExceeded as e:
            self.note(f"punch-up skipped: {e}")
            return s
        s2, lg = W.apply_edits(s, ed, protect=protect)
        h1, h2 = len(self.checks(s).hard), len(self.checks(s2).hard)
        if h2 > h1 or s2.runtime_s() > s.runtime_s() * 1.03:
            self.note(f"punch-up rejected (hard {h1} -> {h2}, runtime {s.runtime_s():.0f} -> {s2.runtime_s():.0f})")
            return s
        cands = [J.Candidate("before", "\n\n".join(" ".join(x.vo for x in p) for p in s.paragraphs()), self.lead_family),
                 J.Candidate("punched", "\n\n".join(" ".join(x.vo for x in p) for p in s2.paragraphs()), self.lead_family)]
        r = self.tourney("punch", "repair", cands, CR.SEQUENCE_CRITERION.replace("THE NEXT SEQUENCE of the video (the script so far is given as context)", "THE WHOLE SCRIPT"), kind="rr")
        if r[0] == "punched":
            self.note(f"punch-up kept ({len(ed.edits)} edits)")
            return s2
        self.note("punch-up lost to the unpunched script; reverted")
        return s

    def stage_direct(self, s: DirectedScriptV4) -> DirectedScriptV4:
        def run():
            d, notes = W.direct(self.client, self.roles["director"], s, self.arch, agent="direct.chunk")
            for n in notes[:20]:
                self.note(f"direct: {n}")
            return d
        try:
            d = self.ck.step("14_direct", DirectedScriptV4, run)
        except BudgetExceeded as e:
            self.note(f"direction pass skipped (code defaults): {e}")
            d = W.autodirect(s.model_copy(deep=True), self.arch)
        if [x.vo for x in d.sentences] != [x.vo for x in s.sentences]:  # the director never changes the narration
            d = W.autodirect(s.model_copy(deep=True), self.arch)
        return safe_display(C.retime(d))

    def stage_audit(self, s: DirectedScriptV4) -> DirectedScriptV4:
        try:
            au = self.ck.step("15_audit", W.Audit, lambda: W.audit(self.client, self.roles["auditor"], self.fs, s,
                                                                    agent="factcheck.audit"))
        except BudgetExceeded as e:
            self.note(f"fact audit skipped: {e}")
            return s
        edits = SentenceEdits(edits=[SentenceEdit(i=v.sentence, vo=v.fix, ev=[], f=[], why=f"{v.rule}: {v.why}")
                                     for v in au.violations if 0 <= v.sentence < len(s.sentences)])
        for v in au.violations:
            self.note(f"audit: [{v.sentence}] {v.rule}: {v.why[:120]}")
        if not edits.edits:
            return s
        added = [e.i for e in edits.edits if K.HEDGE.search(e.vo) and not K.HEDGE.search(s.sentences[e.i].vo)]
        if added:  # applied anyway (a fact fix outranks style), but the honesty check will see them
            self.note(f"audit added hedges at sentences {added}; the honesty check counts them")
        s2, lg = W.apply_edits(s, edits)
        return safe_display(W.autodirect(C.retime(s2), self.arch))

    def stage_factgate(self, s: DirectedScriptV4) -> tuple[DirectedScriptV4, dict]:
        if self.skip_factgate:
            return s, {"status": "SKIPPED", "blockers": [], "note": "--no-factgate"}
        sp, dp = D.plain_texts(s)
        gate_out = self.out / "factcheck"
        gate_out.mkdir(parents=True, exist_ok=True)
        try:
            rep = (self.gate_fn or run_factgate)(gate_out, sp, dp, self)
        except BudgetExceeded as e:
            return s, {"status": BUDGET_EXHAUSTED, "blockers": [], "incomplete": [str(e)]}
        new_sp = rep.get("final_spoken")
        new_dp = rep.get("final_display")
        if new_sp and new_sp.strip() != sp.strip():
            s = map_back(s, new_sp, new_dp or new_sp, rep.get("edits", []))
            s = safe_display(W.autodirect(C.retime(s), self.arch))
        return s, rep

    def stage_final_gate(self, s: DirectedScriptV4) -> dict:
        if not self.x.champion.strip():
            return {"pass": None, "note": "no champion given: the gate was not run"}
        qualified = [j for j, r in self.qual.items() if r.qualified()]
        if not qualified:
            return {"pass": False, "note": "no qualified judge: the gate cannot pass", "wins": 0, "valid": 0}
        new = J.Candidate("new", "\n\n".join(" ".join(x.vo for x in p) for p in s.paragraphs()), self.lead_family)
        champ = J.Candidate("champion", self.x.champion, self.x.champion_family)
        return self.stash("17_final_gate", lambda: J.final_gate(self.client, new, champ, qualified,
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
            stage = "qualify"
            self.stage_qualify()
            stage = "architect"
            self.stage_architect()
            stage = "moments"
            mom = self.stage_moments()
            stage = "draft"
            s = self.ck.step("08_draft", DirectedScriptV4, lambda: self.stage_draft(mom))
            self.gate_carry("draft", text=" ".join(x.vo for x in s.sentences))
            stage = "repair"
            s = self.ck.step("10_repaired", DirectedScriptV4, lambda: self.repair_loop(s, tag="draft", protect=self.protected))
            stage = "tableread"
            s, tr = self.stage_tableread(s)
            s = self.ck.step("12_after_windows", DirectedScriptV4, lambda: s)
            stage = "punch"
            s = self.ck.step("13_punched", DirectedScriptV4, lambda: self.stage_punch(s, tr))
            s = self.ck.step("13_repaired", DirectedScriptV4, lambda: self.repair_loop(s, tag="post", rounds=2,
                                                                                       protect=self.protected))
            stage = "direct"
            s = self.stage_direct(s)
            stage = "audit"
            s = self.ck.step("15_audited", DirectedScriptV4, lambda: self.stage_audit(s))
            stage = "factcheck"
            s, gate = self.stage_factgate(s)
            s = self.ck.step("16_after_gate", DirectedScriptV4, lambda: s)
            # a last code-only repair of anything the fact fixes broke (directed checks on)
            rep = self.checks(s, directed=True)
            if rep.hard:
                s = self.repair_loop(s, tag="final", rounds=1, directed=True, protect=self.protected)
                s = safe_display(W.autodirect(C.retime(s), self.arch))
                rep = self.checks(s, directed=True)
            self.gate_carry("final", text=" ".join(x.vo for x in s.sentences))
            stage = "judge"
            try:
                fg = self.stage_final_gate(s)
            except BudgetExceeded as e:
                fg = {"pass": False, "note": f"budget: {e}"}
            return self.finish(s, rep, gate, fg)
        except PipelineStop as e:
            return Result(e.status, e.reasons, e.stage)
        except BudgetExceeded as e:
            return Result(BUDGET_EXHAUSTED, [str(e)], stage)

    def finish(self, s: DirectedScriptV4, rep: C.Report, gate: dict, fg: dict) -> Result:
        write_outputs(self.out, s, rep, gate, fg, self)
        reasons = []
        if rep.hard:
            reasons.append(f"{len(rep.hard)} hard check failures remain (check_report.md)")
        gst = gate.get("status", "")
        if gst not in ("LOCKED", "SKIPPED"):
            reasons += [f"fact gate {gst}: {b}" for b in (gate.get("blockers") or [])[:6]] or [f"fact gate {gst}"]
        if fg.get("pass") is False:
            reasons.append(f"did not beat the champion: {fg.get('wins', 0)} of {fg.get('valid', 0)} ({fg.get('note', '')})")
        if not reasons:
            status = LOCKED
            update_champion(self.x.story_id, self.out / "final.txt", fg, self.champions)
        elif gst == "BLOCKED" and not rep.hard and fg.get("pass") is not False:
            status = BLOCKED
        elif gst == BUDGET_EXHAUSTED:
            status = BUDGET_EXHAUSTED
        else:
            status = NEEDS_REPAIR
        return Result(status, reasons, "final", s, rep, {"fact_gate": gate, "final_gate": fg})


# ---------------------------------------------------------------- helpers outside the class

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


def map_back(s: DirectedScriptV4, new_sp: str, new_dp: str, edits: list[dict]) -> DirectedScriptV4:
    """The fact gate's fixed narration back onto the directed script. Same sentence count: replace in place (the
    labels stay). Otherwise apply the gate's sentence edits back to front."""
    sp = [x for p in new_sp.split("\n\n") for x in T.sentences(p.strip()) if x.strip()]
    dp = [x for p in new_dp.split("\n\n") for x in T.sentences(p.strip()) if x.strip()]
    out = s.model_copy(deep=True)
    if len(sp) == len(out.sentences):
        for x, a, b in zip(out.sentences, sp, dp if len(dp) == len(sp) else sp):
            if a != x.vo:
                x.vo, x.display, x.visual = a, b, None
        return out
    # The gate splits the narration with its own sentence splitter (it keeps a closing quote and the next sentence
    # together, for one), so its indices are not ours: locate each edit by its spoken_before text instead, as a
    # run of one or more of our sentences, nearest the gate's index. An edit whose text is not found is skipped.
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
    (out / "final_gate.md").write_text("\n".join(G) + "\n")
    (out / "fact_gate.json").write_text(json.dumps({k: v for k, v in gate.items() if not k.startswith("final_")}, indent=1, default=str))
    (out / "run_log.md").write_text("# Run log\n\n" + "\n".join(f"- {x}" for x in eng.log) + "\n")
    (out / "spend.json").write_text(json.dumps(eng.ledger.summary(), indent=1))
