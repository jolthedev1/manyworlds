"""Craft rules mined from the judges' written reasons, each a free, deterministic check.

Every rule here started as a complaint the paid judges kept writing about the side they voted against (the
`evidence` field quotes the kind of reason it came from; `python -m studio.flywheel mine` counts how often each
rule's theme appears in the harvested reasons). A rule returns hits: (sentence index, the offending text). Its
score on a script is hits per 1,000 words (`rate`) or 0/1 (`flag`). Whether a rule *predicts* the judges is measured,
not assumed: studio.flywheel.mine scores every rule against the gold pairs and keeps only those that agree with
the judges more often than not, on the training pairs, by a margin.

A rule with `bonus=True` marks something the judges reward (fewer hits is worse), e.g. an ending that lands on
the viewer.
"""
from __future__ import annotations

import re
from dataclasses import dataclass
from functools import cached_property
from typing import Callable

from ..story import textkit as K


@dataclass
class Hit:
    sentence: int
    text: str


class Doc:
    """A script as the ear gets it: paragraphs of sentences."""

    def __init__(self, text: str):
        self.text = text.strip()
        self.paras: list[list[str]] = []
        for p in re.split(r"\n\s*\n", self.text):
            ss = [s.strip() for s in K.sentences(" ".join(p.split())) if s.strip()]
            if ss:
                self.paras.append(ss)
        self.sentences = [s for p in self.paras for s in p]
        self.para_of = [k for k, p in enumerate(self.paras) for _ in p]

    @cached_property
    def words(self) -> int:
        return max(1, len(self.text.split()))

    def para_text(self, k: int) -> str:
        return " ".join(self.paras[k])


@dataclass
class Rule:
    id: str
    title: str             # what the rule detects, in the judges' terms
    note: str              # the revision note a writer gets (studio.flywheel.notes_for)
    themes: tuple          # regexes over judges' reasons that voice this complaint (the mining evidence)
    fn: Callable[[Doc], list[Hit]]
    kind: str = "rate"     # rate (hits per 1,000 words) | flag (0/1) | count (hits; equal counts abstain)
    bonus: bool = False    # True: the judges reward this (more is better)
    evidence: str = ""     # a typical reason it was mined from (paraphrased)

    def hits(self, doc: Doc) -> list[Hit]:
        return self.fn(doc)

    def score(self, doc: Doc) -> float:
        h = self.hits(doc)
        v = (1.0 if h else 0.0) if self.kind == "flag" else float(len(h)) if self.kind == "count" else \
            1000.0 * len(h) / doc.words
        return -v if self.bonus else v


def _rx(pattern: str) -> Callable[[Doc], list[Hit]]:
    r = re.compile(pattern, re.I)

    def fn(d: Doc) -> list[Hit]:
        return [Hit(i, s) for i, s in enumerate(d.sentences) if r.search(s)]
    return fn


# ------------------------------------------------------------------ sentence patterns

SIGNPOST = (r"\b(?:hold on to (?:that|this|it|twelve|the)|park (?:that|this|the)|keep (?:that|this) (?:in mind|number)|"
            r"remember (?:that|this) (?:number|name|word|date)|(?:it|that|this|they|he|she) (?:comes?|will come) back"
            r"(?: (?:at|later|in))?|we(?:'ll| will) (?:come back|get (?:back )?to|return)|more on (?:that|this) later|"
            r"wait for it|here'?s the (?:thing|catch|kicker|twist)|here is the (?:thing|catch|kicker)|"
            r"(?:and|but) there is a second|had more to say|we know now|we still (?:have not|haven't)|"
            r"read (?:the|those|that) (?:first )?(?:words|line|sentence|paragraph) again|stay with me|bear with me|"
            r"that'?s (?:where|when) (?:it|things) gets?|(?:the|that) (?:first|second|third) (?:one|thing) (?:is|comes)|"
            r"spoiler|we'?ll see (?:why|how)|you'?ll see (?:why|how)|as we'?ll see|keep an eye on)\b")

META = (r"\b(?:this (?:story|video|episode|script|documentary)|the famous version|honest footnote|footnote|"
        r"the record I'?ve seen|I'?ve seen|let me (?:explain|be clear|tell)|let'?s (?:look|start|go back|talk|be clear)|"
        r"we'?re going to|in this (?:video|episode)|the (?:short|long) version|for the record|to be clear|"
        r"misses the (?:part|point)|that version)\b")

LABEL = (r"\b(?:ha(?:ve|s) a name for (?:this|that|it)|there'?s a (?:word|name|term) for|(?:is|was) called|"
         r"known as|in other words|put (?:simply|another way|differently)|think of it as|that is to say|"
         r"what (?:this|that) means is|which is to say|the technical term|economists call|insurers call)\b")

HYPOTHETICAL = r"\b(?:say you|imagine (?:you|that|a|being)|suppose|picture (?:this|yourself|a)|what if you|pretend)\b"

HYPE = (r"\b(?:shocking|insane|mind-?blowing|jaw-?dropping|you won'?t believe|game-?changer|little did|everything changed|"
        r"buckle up|the truth is|unbelievable|incredible|crazy|wild(?:est)?|blew up|explosive|bombshell|"
        r"the (?:craziest|wildest|biggest) part|secret(?:ly)?|nobody (?:talks|knew)|what happened next)\b")

DOCKET = (r"\b(?:motions?|counterclaims?|without prejudice|pending|docket|plaintiffs?|defendants?|summary judgment|"
          r"jurisdiction|appeals? court|appellate|filed (?:a|for|suit|an)|filing|8-?k|form [0-9a-z-]+|"
          r"ruling|ruled|dismiss(?:ed|al)|stipulat\w+|discovery|deposition|injunction|breach of contract|"
          r"bankruptcy (?:court|filing|code)|chapter eleven)\b")

EXACT = (r"\b(?:(?:zero|one|two|three|four|five|six|seven|eight|nine|ten|eleven|twelve|thirteen|fourteen|fifteen|"
         r"sixteen|seventeen|eighteen|nineteen|twenty|thirty|forty|fifty|sixty|seventy|eighty|ninety)[- a-z]* point "
         r"(?:zero|one|two|three|four|five|six|seven|eight|nine)|and (?:[a-z]+[- ])?[a-z]+ cents?|\d+\.\d{2,}|\$\d[\d,]*\.\d\d)\b")

SUMMARY_END = (r"\b(?:in the end|ultimately|the lesson|the moral|in short|to sum up|in summary|at the end of the day|"
               r"the takeaway|what (?:this|the) story (?:shows|tells|teaches)|the real story|the point is|"
               r"that'?s the (?:story|lesson|point)|all of (?:this|it) (?:shows|means|comes down))\b")


def _repeated_sentence(d: Doc) -> list[Hit]:
    """A sentence (6+ words) said again, verbatim or nearly (judges: 'repeated verbatim; sounds unedited')."""
    out, seen = [], []
    for i, s in enumerate(d.sentences):
        w = K.norm_words(s)
        if len(w) < 6:
            continue
        cw = set(w)
        for j, prev in seen:
            if K.jaccard(cw, prev) >= 0.8:
                out.append(Hit(i, s))
                break
        seen.append((i, cw))
    return out


def _restated_paragraph(d: Doc) -> list[Hit]:
    """A paragraph whose content words mostly repeat the paragraph before it (restating instead of moving)."""
    out = []
    for k in range(1, len(d.paras)):
        a, b = K.content_words(d.para_text(k - 1)), K.content_words(d.para_text(k))
        if len(b) >= 8 and len(a) >= 8 and len(a & b) / min(len(a), len(b)) >= 0.45:
            first = sum(len(p) for p in d.paras[:k])
            out.append(Hit(first, d.paras[k][0]))
    return out


def _concrete(s: str) -> bool:
    return K.concrete_count(s) > 0


THESIS = (r"\b(?:this is (?:the|a) story|the story of|is a story about|in short|could not have been more different|"
          r"(?:two|three) (?:very )?different|to understand (?:why|how|this)|the famous version|the real question|"
          r"what (?:it|this) (?:means|shows)|everything you know about|the answer (?:is|lies))\b")


def _abstract_open(d: Doc) -> list[Hit]:
    """The script opens on a thesis, not a scene: one of the first two sentences states the argument ('two promises
    that could not have been more different', 'this is the story of how...') before any person acts, or the first
    two sentences hold nothing concrete at all."""
    if not d.sentences:
        return []
    head = d.sentences[:2]
    if any(re.search(THESIS, s, re.I) for s in head):
        return [Hit(0, d.sentences[0])]
    if not any(_concrete(s) for s in head):
        return [Hit(0, d.sentences[0])]
    return []


def _question_ending(d: Doc) -> list[Hit]:
    """The last paragraph asks a question instead of landing ('ends on a question it never answers')."""
    if not d.paras:
        return []
    last = d.paras[-1]
    base = len(d.sentences) - len(last)
    return [Hit(base + i, s) for i, s in enumerate(last) if s.rstrip().endswith("?")]


def _summary_ending(d: Doc) -> list[Hit]:
    """The last paragraph summarises the lesson instead of landing an image."""
    if not d.paras:
        return []
    r = re.compile(SUMMARY_END, re.I)
    last = d.paras[-1]
    base = len(d.sentences) - len(last)
    return [Hit(base + i, s) for i, s in enumerate(last) if r.search(s)]


def _ending_on_viewer(d: Doc) -> list[Hit]:
    """Bonus: the last paragraph lands on the viewer ('brings it back to your own miles')."""
    if not d.paras:
        return []
    last = d.paras[-1]
    base = len(d.sentences) - len(last)
    return [Hit(base + i, s) for i, s in enumerate(last) if re.search(r"\b(?:you|your|yours)\b", s, re.I)][:1]


DATE_FRAG = re.compile(r"^(?:(?:in |on |by )?(?:the [a-z-]+ of )?(?:" + "|".join(K.MONTHS) + r")?[ ,]*"
                       r"(?:nineteen|twenty|two thousand)[a-z -]*|(?:" + "|".join(K.MONTHS) + r")[ ,]+[a-z -]+)[.,]?$", re.I)


def _dateline_openers(d: Doc) -> list[Hit]:
    """Paragraphs that open on a bare date ('Nineteen eighty-one.', 'March, twenty twenty-one, and ...'): three or
    more read like a police blotter."""
    out = []
    for k, p in enumerate(d.paras):
        s = p[0]
        head = re.split(r"[.,]", s, maxsplit=1)[0].strip()
        bare = len(s.split()) <= 5 and DATE_FRAG.match(s.rstrip(".").strip())
        lead = len(head.split()) <= 5 and DATE_FRAG.match(head) and not head.lower().startswith(("in ", "by ", "on "))
        if bare or lead:
            out.append(Hit(sum(len(q) for q in d.paras[:k]), s))
    return out if len(out) >= 3 else []


def _question_stack(d: Doc) -> list[Hit]:
    """Two or more questions in a row ('stacked rhetorical questions')."""
    out = []
    for i in range(1, len(d.sentences)):
        if d.sentences[i].rstrip().endswith("?") and d.sentences[i - 1].rstrip().endswith("?"):
            out.append(Hit(i, d.sentences[i]))
    return out


def _long_sentences(d: Doc) -> list[Hit]:
    """Sentences over 32 words: written to be read, not heard ('a mouthful', 'dense')."""
    return [Hit(i, s) for i, s in enumerate(d.sentences) if len(s.split()) > 32]


def _figure_pileup(d: Doc) -> list[Hit]:
    """Three or more spoken figures (not years) in one sentence ('the rate and the dollar figure arrive back to back')."""
    return [Hit(i, s) for i, s in enumerate(d.sentences) if len(K.spoken_figures(s)) >= 3]


def _tail_docket(d: Doc) -> list[Hit]:
    """Legal or filing procedure in the final third, after the story's question is answered ('docket cleanup')."""
    r = re.compile(DOCKET, re.I)
    n = len(d.sentences)
    return [Hit(i, s) for i, s in enumerate(d.sentences) if i >= 2 * n // 3 and r.search(s)]


def _abstract_lead_paragraphs(d: Doc) -> list[Hit]:
    """A paragraph that opens on an abstract sentence (no person, figure, place or object) before a concrete one."""
    out = []
    base = 0
    for p in d.paras:
        if len(p) >= 2 and not _concrete(p[0]) and K.abstract_count(p[0]) >= 1:
            out.append(Hit(base, p[0]))
        base += len(p)
    return out


def _short_restatement(d: Doc) -> list[Hit]:
    """A short sentence (<= 6 words) whose content words were all said in the previous two sentences: restating
    the obvious ('Expansion takes cash.' after the deal was explained)."""
    out = []
    for i in range(2, len(d.sentences)):
        cw = K.content_words(d.sentences[i])
        if 1 <= len(cw) and len(d.sentences[i].split()) <= 6:
            prev = K.content_words(d.sentences[i - 1] + " " + d.sentences[i - 2])
            if cw <= prev:
                out.append(Hit(i, d.sentences[i]))
    return out


VAGUE = (r"\b(?:a lot of|lots of|a bunch of|tons? of|a ton of|a huge amount of|a big (?:city|company|bank|firm|number|sum)|"
         r"some (?:company|bank|firm|city|guy|money)|a certain (?:amount|number|company)|countless|a whole lot)\b")

ROLE = (r"\b[Tt]he (?:customer|passenger|chief executive|executive|ceo|founder|buyer|seller|investor|employee|"
        r"banker|lawyer|traveller|traveler|member|man|woman)\b(?!'s (?:name|own))")


def _role_for_name(d: Doc) -> list[Hit]:
    """One person carried by a role ('the customer', 'the chief executive') three or more times: someone the
    listener can't care about. Counts the same role recurring, so a passing 'the man' or 'the passenger' is fine."""
    r = re.compile(ROLE)
    by: dict[str, list[Hit]] = {}
    for i, s in enumerate(d.sentences):
        for m in r.finditer(s):
            by.setdefault(m.group(0).lower(), []).append(Hit(i, s))
    out = [h for hs in by.values() if len(hs) >= 3 for h in hs]
    return sorted(out, key=lambda h: h.sentence)


def _and_then(d: Doc) -> list[Hit]:
    """Sentences that open on 'And then' (two or more: 'grating, monotonous openers')."""
    hits = [Hit(i, s) for i, s in enumerate(d.sentences) if re.match(r"(?i)and then\b", s)]
    return hits if len(hits) >= 2 else []


def _answered_at_once(d: Doc) -> list[Hit]:
    """A question answered in the very next sentence ('answers its own hook immediately and deflates it')."""
    out = []
    for i in range(1, len(d.sentences)):
        if d.sentences[i - 1].rstrip().endswith("?") and d.para_of[i] == d.para_of[i - 1] and \
                re.match(r"(?i)(?:because|the answer|simple|short answer|here'?s why|it was because)\b", d.sentences[i]):
            out.append(Hit(i, d.sentences[i]))
    return out


RULES: list[Rule] = [
    Rule("signpost", "signposting that tells the listener to wait or remember ('hold on to that number', "
         "'park the second one', 'here's the thing', 'it comes back at the end')",
         "Cut the signposts: don't tell the listener to hold on, park, remember or wait. Make the next line earn "
         "the attention instead.",
         (r"signpost", r"hold on to", r"park the", r"wait for", r"stall", r"instruction to wait", r"comes back"),
         _rx(SIGNPOST), evidence="'Park the second one; it comes back at the very end.' Over-signposting that breaks immersion."),
    Rule("meta_telling", "the narrator talks about the telling ('this story', 'the famous version', "
         "'honest footnote', 'the record I've seen')",
         "Stop narrating the narration: no talk about 'this story', 'the famous version' or footnotes. Tell the "
         "story itself.",
         (r"meta-", r"fourth-wall", r"steps out of the story", r"table of contents", r"syllabus"),
         _rx(META), evidence="'But that version misses the part that actually explains the business decision.'"),
    Rule("hedge", "hedged facts the narrator won't own ('by the reported account', 'what, if anything', "
         "'the record doesn't say')",
         "Own the facts you can source and cut the ones you can't; one clear caveat beats a hedge on every line.",
         (r"hedg", r"won't own", r"disclaimer", r"shrug"),
         lambda d: [Hit(i, s) for i, s in enumerate(d.sentences) if K.HEDGE.search(s) or
                    re.search(r"\bwhat, if anything\b|\bdoesn'?t say\b", s, re.I)],
         evidence="'By the reported account...' the narrator won't own a single fact."),
    Rule("label_lecture", "a glossary beat that names a point already made ('insurers have a name for this', "
         "'think of it as', 'in other words')",
         "Don't label or restate a point that has landed ('X have a name for this', 'think of it as', 'in other "
         "words'); move to what happens next.",
         (r"textbook", r"glossary", r"names? a (?:textbook )?(?:concept|point|dynamic)", r"\blabel"),
         _rx(LABEL), evidence="'Insurers have a name for this: adverse selection.' The label repeats a point I already got."),
    Rule("repeated_sentence", "a sentence said twice, verbatim or nearly",
         "A sentence is repeated nearly word for word; say it once.",
         (r"verbatim", r"repeats? lines", r"said twice", r"unedited"),
         _repeated_sentence, evidence="'The prime rate, in nineteen ninety-three, averaged six percent.' repeated verbatim."),
    Rule("restated_paragraph", "a paragraph that restates the one before it",
         "A paragraph mostly restates the one before it; cut it or make it move the story forward.",
         (r"restat", r"redoes", r"point (?:has |had )?already landed", r"a point I already", r"repeats? (?:the|a) point"),
         _restated_paragraph, evidence="'Think of it as the loan again.' The next paragraph redoes math whose point has landed."),
    Rule("abstract_open", "an abstract sentence before any concrete one at the very start (a thesis, not a scene)",
         "Open on something the listener can see: a person, a place, an object or a number, before any thesis.",
         (r"essay", r"thesis", r"wikipedia", r"academic", r"starts like a", r"opens (?:like|as|with) an? (?:essay|thesis|textbook)"),
         _abstract_open, kind="flag", evidence="'Opens as an essay, \"two promises that could not have been more different\"'."),
    Rule("abstract_paragraph_lead", "paragraphs that open on an abstract sentence before a concrete one",
         "Lead paragraphs with the concrete detail (who, where, how much), then the idea.",
         (r"abstract", r"concept-heavy", r"too abstract"),
         _abstract_lead_paragraphs, evidence="'Too abstract for the ear right out of the gate.'"),
    Rule("docket_procedure", "court or filing procedure read out ('denies both sides' motions ... without prejudice')",
         "Cut the procedural steps (motions, filings, counterclaims); keep only the ruling that changes the story.",
         (r"procedur", r"docket", r"filing minutiae", r"paperwork", r"court-procedure"),
         _rx(DOCKET), evidence="'The dense procedural summary of the bankruptcy shelving the counterclaims reads like a court docket.'"),
    Rule("tail_docket", "procedure in the final third, after the question is answered",
         "After the payoff, don't add procedural cleanup; land the ending.",
         (r"procedural (?:tail|cleanup|detour)", r"after the (?:payoff|decisive)", r"keeps explaining", r"credits"),
         _tail_docket, evidence="'The ruling has landed; now I'm listening to docket cleanup.'"),
    Rule("exact_figures", "exact decimals and cents read aloud",
         "Round the figures for the ear; read exact cents or decimals only when the exactness is the joke or the point.",
         (r"decimal", r"cents", r"exact (?:numbers|figures|dollar)", r"trivia"),
         _rx(EXACT), evidence="'Exact cents read aloud' and 'eighteen point eight seven percent' kill the pacing."),
    Rule("figure_pileup", "three or more figures in one sentence",
         "One figure per sentence: split the sentence, or keep the one number the listener should feel.",
         (r"spreadsheet", r"math bogs", r"back-to-back", r"number dump", r"stacking figures", r"too many numbers"),
         _figure_pileup, evidence="'The rate and the dollar figure arrive back-to-back before I'm back with Rothstein.'"),
    Rule("question_ending", "an ending that asks a question instead of landing",
         "End on an image or a line that lands, not on a question.",
         (r"ends? (?:on|by|with) (?:a |an )?(?:new |unanswered |rhetorical )?question", r"opens? (?:a new|another)",
          r"rhetorical question"),
         _question_ending, kind="flag", evidence="'Ends on a question it never answers.'"),
    Rule("summary_ending", "an ending that summarises instead of landing an image",
         "Don't sum up the lesson at the end; land a concrete image or callback and stop.",
         (r"summari[sz]es", r"sums? up", r"moral", r"trail(?:s|ing) off", r"meanders at the close"),
         _summary_ending, kind="flag", evidence="'Trailing off' / 'meanders at the close'."),
    Rule("ending_on_viewer", "an ending that lands on the viewer's own stake ('your own miles')", "",
         (r"your own", r"viewer's own", r"lands? (?:directly )?on (?:me|the viewer|you)", r"stakes (?:mine|personal)", r"brings? (?:it|the story|the legal story|the contract trap) (?:back|home) to"),
         _ending_on_viewer, kind="flag", bonus=True, evidence="'An ending that brings the contract trap back to the viewer's own miles.'"),
    Rule("dateline_openers", "three or more paragraphs that open on a bare date",
         "Vary the paragraph openings: three or more bare-date openers sound like a police blotter.",
         (r"dateline", r"blotter", r"present-tense", r"staccato"),
         _dateline_openers, evidence="'The repeated dateline-style transitions start to feel like a police blotter.'"),
    Rule("question_stack", "two or more questions in a row",
         "One question at a time: stacked rhetorical questions sound like a lecture.",
         (r"stacked", r"rhetorical questions"),
         _question_stack, evidence="'Stacked rhetorical questions right after a great scene.'"),
    Rule("hypothetical", "a hypothetical that pauses the story ('say you had...', 'imagine...')",
         "Replace the hypothetical with what the real person did.",
         (r"hypothetical",),
         _rx(HYPOTHETICAL), evidence="'But say you had the quarter million in nineteen eighty-one.' The hypothetical stalls the story."),
    Rule("hype", "hype and clickbait words",
         "Cut the hype words; let the facts be surprising on their own.",
         (r"\bhype", r"clickbait", r"clich", r"sensational"),
         _rx(HYPE), evidence="'Buries them under repetitive clickbait that destroys momentum.'"),
    Rule("vague_placeholders", "vague placeholders where a specific belongs ('a lot of', 'a big city', 'some company')",
         "Replace the vague placeholders ('a lot of', 'a big city') with the specific name, number or place.",
         (r"placeholder", r"\bvague", r"specifics? for"),
         _rx(VAGUE), evidence="'Swaps specifics for placeholders like \\'a lot of dollars\\' and \\'a big city\\''."),
    Rule("role_for_name", "a person carried by a role ('the customer') instead of a name",
         "Name the person and use pronouns; a recurring role ('the customer', 'the chief executive') is nobody to care about.",
         (r"replaces? (?:the )?names?", r"the customer", r"naming", r"named protagonist", r"real person"),
         _role_for_name, evidence="'Naming Steve Rothstein makes the scene feel real; B\\'s repeated \"the customer\" breaks the rhythm.'"),
    Rule("and_then", "repeated 'And then' sentence openers",
         "Drop the 'And then' openers; let cause and contrast (so, but) carry the turns.",
         (r"and then",),
         _and_then, evidence="'B\\'s repeated \"And then\" openers are grating and monotonous when heard aloud.'"),
    Rule("answered_at_once", "a question answered in the very next sentence",
         "Don't answer a question in the next breath; let it pull the listener forward.",
         (r"answers? (?:it|its own hook) immediately", r"deflat", r"rushes to"),
         _answered_at_once, evidence="'B answers it immediately with a flat, weaker line that deflates curiosity.'"),
    Rule("long_sentences", "sentences over 32 words",
         "Split the long sentences: the listener hears each once, at 155 words a minute.",
         (r"mouthful", r"written to be read", r"long sentences?", r"clumsy sentence"),
         _long_sentences, evidence="'A bit of a mouthful and slightly clumsy sentence construction.'"),
    Rule("short_restatement", "a short line that restates what the last two sentences said ('Expansion takes cash.')",
         "Cut short lines that restate what was just said.",
         (r"restate the obvious", r"tells me something I already know", r"already know"),
         _short_restatement, evidence="'\"Expansion takes cash.\" The narration has paused a good mystery to restate the obvious.'"),
]

BY_ID = {r.id: r for r in RULES}


def features(text: str, rules: list[Rule] | None = None) -> dict[str, float]:
    d = Doc(text)
    return {r.id: r.score(d) for r in (rules or RULES)}


def hits(text: str, rules: list[Rule] | None = None) -> dict[str, list[Hit]]:
    d = Doc(text)
    return {r.id: r.hits(d) for r in (rules or RULES)}


# ------------------------------------------------------------------ story-shape rules (studio.story.shape)
# The salad-oil critique's ranked systemic rules (docs/audit/critiques/salad_oil_v1.md), as plain-text checks.
# All are measured with mine.table(items, rules=SHAPE_RULES) (docs/STORY_ENGINE.md, "Story shape"). Only the three
# that raised the ranker's held-out agreement on BOTH sets join RULES (IN_RANKER): judged 78.3% -> 85.0%, built
# 87.0% -> 88.9% (leave-one-group-out). The rest stay out: adding all seven that fire lowered built to 85.2%.

def _shape(rule: str) -> Callable[[Doc], list[Hit]]:
    def fn(d: Doc) -> list[Hit]:
        from ..story import shape as S
        out = []
        for f in S.check(d.text, only=(rule,)):
            key = re.sub(r"\s+", " ", f.text)[:40]
            i = next((k for k, s in enumerate(d.sentences) if key and key in s), 0)
            out.append(Hit(i, f.msg))
        return out
    return fn


SHAPE_RULES: list[Rule] = [
    Rule("shape_cold_open", "a cold open missing 2+ of: a person, a place, a date, an object, a money figure, a question",
         "Open on a person at a place on a date, with a physical object, a money figure and a question the viewer feels.",
         (r"cold open", r"no (?:name|year|money|stakes)", r"no hook"), _shape("cold_open"), kind="flag"),
    Rule("shape_opening_contrast", "no money figure set against another in the first 150 words",
         "Put the starkest contrast in the record (paper against oil, price against value) in the first 150 words.",
         (r"buried", r"should be the cold open", r"payoff at minute"), _shape("opening_contrast"), kind="flag"),
    Rule("shape_tease", "a tease paid late (300+ words) or paid with a bare figure",
         "Pay every tease within about 300 words, and make the payoff more vivid than the setup.",
         (r"tease", r"withh[eo]ld", r"unpaid", r"frustration"), _shape("tease"), kind="count"),
    Rule("shape_recap", "a paragraph before 70% that mostly re-says what came before",
         "Cut the recap paragraphs: before the last third, every paragraph moves the story.",
         (r"recap", r"restat", r"stalling"), _shape("recap"), kind="count"),
    Rule("shape_repetition", "a non-name phrase (3+ words), weekday or figure said more than 3 times",
         "Say each motif at most three times; a repeated phrase becomes a tic.",
         (r"repeat", r"motif", r"tic\b", r"quota"), _shape("repetition"), kind="count"),
    Rule("shape_new_figures", "more than 2 new figures in a paragraph",
         "At most two new figures a paragraph; let the screen carry the rest.",
         (r"number fog", r"too many (?:numbers|figures)", r"spreadsheet"), _shape("new_figures"), kind="count"),
    Rule("shape_figure_conflict", "different values for the same quantity said in the script",
         "One canonical value per quantity; drop the others or say once that accounts differ.",
         (r"conflicting", r"unreconciled", r"which number"), _shape("figure_conflict"), kind="count"),
    Rule("shape_entity_label", "look-alike entities with a bare 'the exchange'",
         "Give look-alike entities fixed, distinct labels and use them every time.",
         (r"ambiguous", r"which exchange", r"referent"), _shape("entity_label"), kind="count"),
    Rule("shape_ending", "an ending without the opening's person or image, or on the smallest figure",
         "End on the opening's person and image, changed, and on the largest consequence.",
         (r"callback", r"smallest number", r"ending"), _shape("ending"), kind="count"),
    Rule("shape_spine", "institutions, not people, are the subjects of the sentences",
         "Give the spine to a person: people do things in the sentences, institutions are where it happens.",
         (r"institution", r"no face", r"procedural"), _shape("spine"), kind="flag"),
]

BY_ID.update({r.id: r for r in SHAPE_RULES})

IN_RANKER = ("shape_repetition", "shape_ending", "shape_cold_open")
RULES.extend(r for r in SHAPE_RULES if r.id in IN_RANKER)
