"""The shot planner's one model pass (optional): short on-screen labels per unit, one call per chapter, cached.

The deterministic planner already writes every label it needs from the narration (the words after a figure, the
clause a date opens). The model only makes them read like an editor wrote them:

- figure_label: what a number is, in <= 26 characters ("cash burned a day", not "of cash a day That's");
- chart_title: a <= 40-character headline for a comparison or bar chart built on the unit;
- card: for a question or thesis line, a <= 28-character text card ("WHY LEND AGAINST MILES?");
- timeline_label: a <= 40-character label for the dated event the unit names;
- type_card: for every unit, the 2-5 of its OWN words that stand alone as on-screen text when no picture fits
  ("RECEIPTS GO TO THE BANKS", not the fragment "THOSE RECEIPTS ON TO BANKS"); checked to be words the unit says.

Every answer is checked (lengths, figures it may not invent) and dropped if it fails; the plan stays valid with
no model at all. Responses are cached by prompt (`studio.cache`, kind "llm"), so re-planning costs nothing.
"""
from __future__ import annotations

import hashlib
import json
import re

from pydantic import BaseModel, Field

from .inputs import norm
from .intent import MONTHS, STOP
from .model import Inputs, Unit

AGENT = "planner.labels"
MODEL = "claude-sonnet-5-5"


class UnitLabel(BaseModel):
    id: str
    figure_label: str | None = Field(None, description="what the unit's key number is, <= 26 chars, lower case")
    chart_title: str | None = Field(None, description="a headline for a chart on this unit, <= 40 chars")
    card: str | None = Field(None, description="only for a question or thesis line: <= 28 chars, upper case")
    timeline_label: str | None = Field(None, description="only when the unit names a dated event: <= 40 chars")
    type_card: str | None = Field(None, description="2-5 of the unit's own words that read as a complete phrase on "
                                                    "their own, <= 28 chars, upper case")


class ChapterLabels(BaseModel):
    units: list[UnitLabel]


SYSTEM = ("You label shots for a finance documentary. Short, concrete, editor-grade on-screen text. Never invent a "
          "number, a name or a claim that the narration does not say. Leave a field null when it does not apply.")


def _prompt(chapter: str, units: list[Unit]) -> str:
    rows = []
    for u in units:
        it = u.intent
        bits = [f"{u.id}: \"{u.display or u.text}\""]
        if it.figures:
            bits.append("figures: " + ", ".join(f.display for f in it.figures))
        if it.dates:
            bits.append("dated: " + ", ".join(d.date for d in it.dates))
        if it.question:
            bits.append("QUESTION")
        rows.append(" | ".join(bits))
    return (f"Chapter: {chapter}\n\nUnits (one shot each):\n" + "\n".join(rows) +
            "\n\nFor each unit return its id and, where it applies: figure_label (what the first figure is), "
            "chart_title, card (only for QUESTION units or the chapter's thesis line), timeline_label (only for "
            "dated units), and type_card for EVERY unit: 2-5 of that unit's own words, in its order or nearly, "
            "that make sense alone on screen (a subject and what it does, or a concrete noun phrase; never a "
            "phrase that ends on 'of', 'was', 'the' or another word that needs the rest of the sentence).")


def _ok(text: str | None, n: int, source: str) -> str | None:
    if not text:
        return None
    t = " ".join(str(text).split())
    if not t or len(t) > n:
        return None
    nums = re.findall(r"\d[\d.,]*", t)
    if any(x.replace(",", "") not in source.replace(",", "") for x in nums):
        return None   # a number the narration does not show
    return t


def label_units(inp: Inputs, units: list[Unit], llm, *, say=print, budget_usd: float = 0.5) -> float:
    """Fill units' labels from one model call per chapter. Returns the spend (USD) of calls actually made."""
    from ..cache import cache
    from ..llm import llm_spent
    store = cache("llm")
    spent0 = llm_spent()
    by_ch: dict[int, list[Unit]] = {}
    for u in units:
        by_ch.setdefault(u.chapter, []).append(u)
    for ch, us in sorted(by_ch.items()):
        prompt = _prompt(us[0].chapter_title, us)
        key = hashlib.sha256(json.dumps([AGENT, MODEL, SYSTEM, prompt]).encode()).hexdigest()
        hit = store.lookup(key, ".json")
        if hit is not None:
            res = ChapterLabels.model_validate_json(hit.read_text())
        else:
            if llm_spent() - spent0 >= budget_usd:
                say(f"[planner] label budget spent; chapter {ch} keeps its rule labels")
                continue
            try:
                res = llm.structured(system=SYSTEM, prompt=prompt, schema=ChapterLabels, agent=AGENT,
                                     video_id=inp.video_id, model=MODEL)
            except Exception as e:  # noqa: BLE001 - the plan is valid without labels
                say(f"[planner] labels for chapter {ch} failed ({str(e)[:120]}); rule labels kept")
                continue
            store.put_bytes(key, res.model_dump_json().encode(), ".json")
        by_id = {x.id: x for x in res.units}
        for u in us:
            lab = by_id.get(u.id)
            if lab is None:
                continue
            src = (u.display or "") + " " + " ".join(f.display for f in u.intent.figures)
            it = u.intent
            fl = _ok(lab.figure_label, 34, src)
            if fl:
                fl = proper_case(fl, src)
            if fl and it.figures:
                it.labels[it.figures[0].key()] = fl
            t = _ok(lab.chart_title, 40, src)
            if t:
                it.title = t
            c = _ok(lab.card, 28, src)
            if c and it.question:
                it.labels["card"] = c.upper()
            tc = _ok(lab.type_card, 28, src)
            if tc and type_card_ok(tc, u.text):
                it.labels["type"] = tc.upper()
            tl = _ok(lab.timeline_label, 40, src)
            if tl:   # the node shows its date already: no date in the label
                tl = re.sub(r"^\s*(?:19|20)\d\d\s*:\s*", "", tl)
                tl = re.sub(r",?\s*(?:(?:" + "|".join(MONTHS) + r")\s+\d{1,2},?\s*)?(?:19|20)\d\d\b", "", tl).strip(" ,")
            said = {norm(w) for w in u.text.split()}
            content = [norm(w) for w in re.findall(r"[\w$%.']+", tl or "") if norm(w) and norm(w) not in STOP]
            if tl and content and sum(w in said for w in content) < 0.6 * len(content):
                tl = None   # the node lands on its spoken words: a label the narration does not say cannot
            if tl and len(tl) >= 6 and it.dates:
                it.dates[0].label = tl
    return llm_spent() - spent0


_DANGLING = {"of", "the", "a", "an", "to", "was", "were", "is", "are", "and", "or", "but", "for", "with", "its", "his",
             "her", "their", "on", "in", "at", "by", "from", "had", "has", "have", "would", "could", "that", "which"}


def type_card_ok(card: str, said: str) -> bool:
    """A type card the viewer reads while the narrator says it: 2-5 words, every content word spoken in the unit
    (so it lands in sync), not ending on a word that needs the rest of the sentence."""
    ws = [norm(w) for w in card.split() if norm(w)]
    if not 2 <= len(ws) <= 5 or ws[-1] in _DANGLING:
        return False
    spoken = {norm(w) for w in said.split()}
    content = [w for w in ws if w not in STOP]
    return bool(content) and all(w in spoken for w in content)


__all__ = ["label_units", "ChapterLabels", "UnitLabel", "type_card_ok"]


def proper_case(label: str, src: str) -> str:
    """A lower-case label with the narration's names put back in capitals: the label prompt asks for lower case,
    and salad_back's ledger read "number beside haupt's name". A word the narration only ever writes capitalised
    (never in lower case) is a name; it takes the narration's casing."""
    cased: dict[str, str] = {}
    lower: set[str] = set()
    for m in re.finditer(r"[A-Za-z][\w'’&.-]*", src):
        w = m.group(0)
        if re.search(r"(^|[.!?:\"“]\s*)$", src[:m.start()]):
            continue   # a sentence's first word is capitalised whatever it is
        if w[0].isupper():
            cased.setdefault(w.lower(), w)
        else:
            lower.add(w.lower())
    def fix(m: re.Match) -> str:
        w = m.group(0)
        k = w.lower()
        return cased[k] if k in cased and k not in lower and w.islower() else w
    return re.sub(r"[A-Za-z][\w'’&.-]*", fix, label)
