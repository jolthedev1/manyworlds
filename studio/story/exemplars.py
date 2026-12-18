"""Craft examples for the author brief: what the strongest Line Item scripts actually do, shown on their own lines.

Two sources, both judged better than what the engine wrote:
- the ep02 champion (script_lab/final.txt), which beat Story Engine v4 eight verdicts to none: the exact-cents
  detail, Bag Rothstein planted early and paid as a joke, callbacks that close the circle;
- the audit's rewrite of the ep02 open (docs/audit/ep02_rewrite_first90s.md), which beat the champion's open eight
  to none: scene first, the micro-question closed fast, a parked plant, a reversal in two words. It is passed
  through degrade.fact_safe, which removes the one scene detail it invented (an agent refusing a boarding pass).

They teach moves and a voice. They are not templates: the brief says so, and harm.lifted rejects a pass that
reuses a six-word run from the exemplar.
"""

from __future__ import annotations

from .degrade import _rewrite_vo

CRAFT_EXAMPLES = [
    ("THE EXACT DETAIL, AND A LINE THAT NOTICES IT",
     "\"The main pass, after a credit for an older one, came to two hundred and thirty-three thousand, five hundred "
     "and nine dollars, and ninety-three cents. Somebody at American typed the ninety-three cents.\"",
     "A figure to the cent is proof the narrator read the document, and the second sentence turns proof into a "
     "smile. Find the one figure in this story precise enough to be funny, say it whole, then notice it."),
    ("PLANT THE BOMB EARLY, LET ITS STRANGENESS CARRY IT, PAY IT AS A JOKE THAT IS ALSO THE VERDICT",
     "Open: \"the airline's case against him will come down to a passenger named Bag Rothstein.\" Nothing more. "
     "Payoff, minutes later: \"Another was Bag Rothstein. Bag Rothstein never once complained about the legroom.\"",
     "Name the strangest true detail in the first ninety seconds and refuse to explain it. Do not tell the viewer "
     "to remember it (\"hold on to\", \"park it\"): a detail that strange holds itself, and the instruction is the "
     "line the judges quote as where they would leave. When it pays, the joke and the evidence are the same line."),
    ("CALLBACKS THAT CLOSE THE CIRCLE",
     "The open: the pass ends \"with a letter\". The last line: \"If you have miles, you hold the other kind of "
     "promise. That one doesn't need a letter.\"",
     "The ending reuses an object from the first minute with its meaning changed. Plan two or three callbacks: an "
     "object, a phrase, a number. The last image is the first image, turned."),
    ("THE MICRO-QUESTION, CLOSED FAST",
     "\"A man walks up to the check-in counter for a flight across the Atlantic, and he has no ticket. He hasn't "
     "bought one in twenty-one years. He doesn't need to.\"",
     "A ten-second question answered at once buys trust for the long questions. Open small, pay small, then open "
     "big."),
    ("THE TWO-WORD REVERSAL",
     "\"Every version of this story you've heard says American made a dumb mistake. It didn't.\"",
     "State what the viewer already believes, then refuse it in two words. It gives the person who knows the story "
     "a reason to stay. Use it once."),
]


def craft_block() -> str:
    L = ["CRAFT EXAMPLES (from Line Item's strongest scripts; learn the MOVE, never reuse the words)"]
    for k, (name, ex, why) in enumerate(CRAFT_EXAMPLES, 1):
        L += [f"{k}. {name}", f"   {ex}", f"   Why it works: {why}"]
    return "\n".join(L)


def style_exemplar() -> str:
    """The fact-safe audit rewrite of the ep02 open (empty if the doc is missing)."""
    return _rewrite_vo().strip()


def exemplar_block() -> str:
    ex = style_exemplar()
    if not ex:
        return ""
    return ("STYLE EXEMPLAR: the strongest ninety seconds Line Item has (it beat the champion's open in eight verdicts "
            "of eight). Study the VOICE and PACE: scene first, short sentences against long, a question closed fast, "
            "the strangest detail planted and parked, a reversal in two words, the viewer's stake last. It is NOT a "
            "template: do not reuse its sentences or copy its shape. A pass that reuses six words in a row from it "
            "is rejected by code.\n\n" + ex)


def lift_guard_text() -> str:
    """Everything the author is shown as an example: the text harm.lifted compares a pass against."""
    return "\n".join([style_exemplar()] + [ex for _, ex, _ in CRAFT_EXAMPLES])
