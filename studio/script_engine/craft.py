"""Craft rules: what the writers' room believes about scripts people finish.

House rules live in studio/craft/house_craft.yaml (built from a study of top channels). This module reads
that file in whatever shape it has, renders it for prompts, and pulls out the few values the code uses
(words per minute, banned phrases, personas). The built-in rules below are the floor: they apply when the
file is missing, and their short "non-negotiables" list applies always.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

HOUSE_CRAFT = Path(__file__).resolve().parents[1] / "craft" / "house_craft.yaml"

WPM = 155  # narration pace of the channel's voice (studio/writing/lab.py WPM)

NON_NEGOTIABLES = """\
- Every factual claim comes from the dossier. Never invent numbers, dates, quotes, people or events. Our own
  arithmetic on dossier numbers is allowed when it is exact; the fact gate checks it.
- Respect the dossier's "Do NOT say" list to the letter.
- Write for the ear: numbers spelled out as spoken ("about twenty-two billion dollars"), no symbols, no digits.
- No cliches or AI tells (see the banned list); no "in this video", no recap of what was just said."""

BUILTIN_RULES = """\
THE HOOK (0:00-0:30)
- Line one is a concrete image, act or number that confirms the title/thumbnail promise. No scene-setting
  preamble, no "In 2020..." throat-clearing unless the date itself is the shock.
- By ~0:15 the paradox or central question is stated in plain words. By ~0:30 the stakes are raised beyond
  the click (this is bigger, stranger or closer to you than you thought) and the payoff is promised
  implicitly: the viewer knows what they will understand by the end.
- Open with motion and specificity; earn context later, only when the viewer wants it.

STRUCTURE
- Beats connect with "but" or "therefore", never "and then". Chronology is a tool, not a structure.
- Something turns at least every 45 seconds: a new question, a reversal, a raised stake, a reveal.
- At most two open loops at once; close them in the order they opened; the central question closes last
  (or a final turn reframes it). Plant every payoff before it is needed.
- Around the middle, flip something the viewer believed a minute ago.
- Escalate: each act's stakes are larger than the last (a number, a company, an industry, the viewer).
- Give the antagonist (a person, a market, an institution, a rule) a real want and a real argument.
- The ending answers the central question in one line, delivers a takeaway the viewer can use or see
  tomorrow, and calls back to the opening image, changed by everything in between. No recap, no moral
  lecture, no "so next time you...".

SPECIFICITY
- Every abstract claim gets a concrete instance: a name, a date, an object, a line from a document.
- One big number per sentence, rounded the way people say it, then made tangible (per person, per day,
  against something the viewer knows). Never three numbers in ten seconds.
- Quote the paper: a short verbatim line from a filing, read like a confession, then translated.
- Put the viewer in a seat at least once (you are the lender / the customer / the CFO) so the facts become
  a decision.

VOICE
- A smart friend explaining a great story at a bar: precise, unhurried, dry, visibly enjoying the trick.
- Humour is understatement and deadpan juxtaposition, roughly once a minute; translate corporate
  euphemism into plain English. Never mock ordinary customers or workers.
- Opinions are allowed when the evidence has earned them. Admit what is not known, briefly: it buys trust.

THE EAR
- Vary sentence length; land the point with a short sentence after a long one; never more than three
  fragments in a row.
- Subject first, verb early; no nested clauses or parentheticals; names before pronouns; explain an
  acronym once or avoid it.
- Each paragraph ends on a button: a short line with a little spin that pulls forward.

COOKIE-CUTTER TELLS TO AVOID
- "Not X. Not Y. Z." more than once per script; "Here's the thing"; "But that's not all"; "Let that sink in";
  "What if I told you"; "It turns out" more than once; "This is the story of"; "Here's why that matters";
  triple adjectives; rhetorical questions back to back; every paragraph ending on a one-word sentence;
  closing on a lesson about greed/innovation/the future.

HANDING OFF TO PICTURES
- Each act has a visual engine (a document, a map, an object, a running diagram) that evolves as the story
  does; motifs return changed. Write lines that can be shown, and say the number when it is on screen."""

BANNED = ["at the end of the day", "buckle up", "here's the kicker", "but that's not all", "delve", "fast forward to",
          "game-changer", "game changer", "here's the thing", "imagine a world", "in a nutshell", "in conclusion",
          "fast-paced world", "it's important to note", "it's no secret", "let that sink in", "let's dive in",
          "little did they know", "needless to say", "plot twist", "spoiler alert", "stay tuned", "tapestry",
          "the answer may surprise you", "the rest is history", "what happened next", "without further ado",
          "what if i told you", "in this video", "this is the story of", "here's why that matters", "testament to",
          "navigate the", "landscape of", "ever-evolving", "unlock the", "embark", "realm", "multifaceted",
          "pivotal", "seamless", "furthermore", "moreover", "and that's exactly", "the secret"]


@dataclass
class Craft:
    rules: str
    source: str  # "house_craft.yaml" or "built-in"
    wpm: int = WPM
    banned: list[str] = field(default_factory=lambda: list(BANNED))
    personas: list[str] = field(default_factory=list)
    raw: Any = None
    path: Path | None = None
    max_turn_gap_s: float = 45.0  # reveal_cadence.max_gap_between_turns_s when the house file sets it
    exit_codes: list[str] = field(default_factory=list)
    rubric: list[dict] = field(default_factory=list)  # critic_rubric.dimensions: {id, weight, ask}

    def lint(self, spoken: str) -> dict:
        """studio.craft.lint() on spoken text when the house file is the full schema (banned phrases, banned
        patterns, rhythm targets); an empty result otherwise. `hard` lists the problems that block a script
        (banned phrases and patterns); rhythm problems are advice for the next pass."""
        if self.path is None:
            return {"problems": [], "hard": []}
        try:
            from studio import craft as house
            r = house.lint(spoken, house.load(self.path))
        except (ValueError, KeyError, ImportError):
            return {"problems": [], "hard": []}
        r["hard"] = [f"banned phrase: {x}" for x in r["banned_phrases"]] + [
            f"{k}: {v['count']} (max {v['max']}): {v['why']}" for k, v in r["patterns"].items()]
        return r

    def rubric_total(self, scores: dict[str, float], exits_per_3_min: float) -> dict | None:
        if self.path is None or not self.rubric:
            return None
        try:
            from studio import craft as house
            return house.rubric_total(scores, exits_per_3_min, house.load(self.path))
        except (ValueError, KeyError, ImportError):
            return None

    def prompt_block(self, limit_words: int = 7000) -> str:
        words = self.rules.split()
        body = self.rules if len(words) <= limit_words else " ".join(words[:limit_words]) + " ..."
        return (f"CRAFT RULES ({self.source})\n{body}\n\nNON-NEGOTIABLES\n{NON_NEGOTIABLES}\n\n"
                f"BANNED PHRASES: {', '.join(sorted(set(self.banned)))}")


def _render_yaml(node: Any, indent: int = 0) -> list[str]:
    pad = "  " * indent
    out: list[str] = []
    if isinstance(node, dict):
        for k, v in node.items():
            if isinstance(v, (dict, list)):
                out.append(f"{pad}{str(k).replace('_', ' ').upper() if indent == 0 else k}:")
                out += _render_yaml(v, indent + 1)
            else:
                out.append(f"{pad}{k}: {v}")
    elif isinstance(node, list):
        for v in node:
            if isinstance(v, (dict, list)):
                sub = _render_yaml(v, indent + 1)
                if sub:
                    out.append(f"{pad}- {sub[0].strip()}")
                    out += sub[1:]
            else:
                out.append(f"{pad}- {v}")
    else:
        out.append(f"{pad}{node}")
    return out


def _find(node: Any, keys: tuple[str, ...]) -> Any:
    """First value under any of `keys`, searched depth-first (the YAML's shape is not fixed)."""
    if isinstance(node, dict):
        for k, v in node.items():
            if str(k).lower() in keys:
                return v
        for v in node.values():
            r = _find(v, keys)
            if r is not None:
                return r
    elif isinstance(node, list):
        for v in node:
            r = _find(v, keys)
            if r is not None:
                return r
    return None


def _strings(v: Any) -> list[str]:
    if isinstance(v, str):
        return [v]
    if isinstance(v, list):
        out = []
        for x in v:
            if isinstance(x, str):
                out.append(x)
            elif isinstance(x, dict):
                out.append("; ".join(f"{k}: {y}" for k, y in x.items() if isinstance(y, (str, int, float))))
        return [s for s in out if s]
    return []


def load_craft(path: Path | None = None) -> Craft:
    """House craft from YAML when it exists (any shape), else the built-in rules."""
    p = Path(path) if path else HOUSE_CRAFT
    if not p.exists():
        return Craft(rules=BUILTIN_RULES, source="built-in")
    import yaml
    data = yaml.safe_load(p.read_text()) or {}
    # the regexes of banned_patterns are for code (lint), not for writers: render their ids and reasons only
    shown = {k: ([{"id": x.get("id"), "max per script": x.get("max"), "why": x.get("why")} for x in v]
                 if k == "banned_patterns" and isinstance(v, list) else v)
             for k, v in data.items()} if isinstance(data, dict) else data
    rendered = "\n".join(_render_yaml(shown))
    c = Craft(rules=rendered + "\n\nBASELINE (built-in, applies where the house rules are silent)\n" + BUILTIN_RULES,
              source=p.name, raw=data, path=p)
    wpm = _find(data, ("wpm", "words_per_minute", "narration_wpm"))
    if isinstance(wpm, (int, float)) and 100 <= wpm <= 220:
        c.wpm = int(wpm)
    banned = _strings(_find(data, ("banned_phrases", "banned", "cliches", "avoid_phrases")))
    c.banned = sorted(set(c.banned) | {b.lower() for b in banned if len(b) < 60})
    c.personas = _strings(_find(data, ("personas", "viewer_personas", "audience_personas", "audience")))
    gap = _find(data, ("max_gap_between_turns_s",))
    if isinstance(gap, (int, float)) and 20 <= gap <= 120:
        c.max_turn_gap_s = float(gap)
    codes = _find(data, ("exit_reason_codes",))
    c.exit_codes = [x if isinstance(x, str) else "; ".join(f"{k}: {v}" for k, v in x.items())
                    for x in codes] if isinstance(codes, list) else []
    dims = _find(data, ("dimensions",))
    c.rubric = [d for d in dims if isinstance(d, dict) and "id" in d] if isinstance(dims, list) else []
    return c
