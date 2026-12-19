"""Table text: a row of a table read out of a page ("Net cash flow ~$330 ~$590 ~80%") is not a passage.

A document quote has to read as a sentence somebody wrote. Research notes and page captures also carry the cells of
a table (a row label and its figures, run together by OCR or copied from a spreadsheet); set on a doc_quote card that
reads as junk (ep01: "Net cash flow ~$330 ~$590 ~80%" from the facts' source note). A text is table-like when its
figures run three or more in a row, or when figures are at least 40% of its words and it has no verb.
"""
from __future__ import annotations

import re

_TOKEN = re.compile(r"\S+")
_NUMERIC = re.compile(r"^[…~≈<>+\-–(]*[$€£¥]?[~≈]?\(?\d[\d,.]*\)?(?:%|[KMBkmb]n?|x|pp|bps)?[),;:.…]*$")
VERBS = frozenset("""
is are was were be been being has have had do does did will would could can may might must shall should
say says said said rose fell grew rise falls rises fall grow grows went goes made make makes paid pay pays owed owes
cost costs took take takes gave give gives held hold holds lost lose loses sold sell sells bought buy buys got get gets
""".split())


def numeric(token: str) -> bool:
    """A cell figure: 330, ~$590, 80%, (12.4), 2.1x, $3.2B."""
    return bool(_NUMERIC.match(token))


def table_like(text: str) -> bool:
    """Whether a passage is a table's cells rather than a sentence (see the module doc)."""
    toks = _TOKEN.findall(text or "")
    if len(toks) < 2:
        return False
    flags = [numeric(t) for t in toks]
    run = best = 0
    for f in flags:
        run = run + 1 if f else 0
        best = max(best, run)
    if best >= 3:
        return True
    words = [re.sub(r"[^a-z']", "", t.lower()) for t, f in zip(toks, flags) if not f]
    verb = any(w in VERBS or (len(w) > 4 and w.endswith("ed")) for w in words)
    return sum(flags) >= 2 and sum(flags) / len(toks) >= 0.4 and not verb
