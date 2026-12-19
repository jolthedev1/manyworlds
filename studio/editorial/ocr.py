"""Scanning errors in quoted documents.

Old newspaper and filing text reaches the research as OCR, and OCR misreads a few letters the same way every time:
'h' as 'li' or 'b' ('tlie', 'wbich'), 'he' as 'le', 'and' as 'aud', 'in' as 'iu', 'ou' as 'on' ('wonld'), digits
for letters ('o1l'), and a word split at the old column's line end ('inven- tories'). A quote set on screen as a
document must read as the document printed it, so a passage with one of these is not shown (salad_back u009:
"Mr. McLarney described how le would take weekly inventories").

Only lowercase tokens are judged: a capitalised 'Le' is a name ('Le Monde'), not a misread 'he'.
"""
from __future__ import annotations

import re

# misreads that are not English words; real words a misread can also make ('lie', 'be', 'bad') are left out
GARBLES = frozenset("""
le tlie tbe tlic tiie thc tbat tliat tlien tben tliem tbem tlius
wbich wliich wlien wben wbo wlio wbat wliat wbile wliile wbere wliere wbether wliether
liis liim lier liave bave liad lias liere tliere tbere tlieir tbeir tliey tbey tliis tbis tliose tbose tliese tbese
witli witbout witliout tbrough tlirough tbough tliough sbould sliould sbe slie sball sliall sucb sucli mucb mucli
eacb eacli botb botli otber otlier
aud iu wonld conld shonld abont withont
""".split())

_TOKEN = re.compile(r"[A-Za-z0-9]+(?:['\u2019][a-z]+)?")
_DIGIT_IN_WORD = re.compile(r"^[a-z]+\d+[a-z]+$")
_LINE_BREAK = re.compile(r"\b([a-z]{2,})- ([a-z]{2,})\b")


def garbles(text: str) -> list[str]:
    """The misread words in a passage, in order (empty when it reads clean)."""
    out = []
    for m in _TOKEN.finditer(text or ""):
        w = m.group(0)
        if w != w.lower():
            continue
        if w in GARBLES or _DIGIT_IN_WORD.match(w):
            out.append(w)
    out += [f"{a}- {b}" for a, b in _LINE_BREAK.findall(text or "")]
    return out
