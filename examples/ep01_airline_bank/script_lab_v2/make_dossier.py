"""Build the research dossier the Script Engine reads for EP01.

The fact base (docs/research/episodes/airline_bank_factbase.md) is the spine: confidence labels, the
"safe to say" and "do NOT say" lists. Verbatim excerpts from the filings it cites are added so the writers
can quote the paper (the specificity pass lives on those lines). Filings are fetched from www.sec.gov
once and cached in data/http_cache/sec/ (not committed).

    PYTHONPATH=. python examples/ep01_airline_bank/script_lab_v2/make_dossier.py
"""

from __future__ import annotations

import html
import re
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
HERE = Path(__file__).resolve().parent
CACHE = ROOT / "data" / "http_cache" / "sec"
UA = "manyworlds-studio research (contact via repository)"

# (label, url, start marker, end marker, max words)
EXCERPTS = [
    ("MileagePlus investor presentation, June 15, 2020 (Ex. 99.1 to United's 8-K)",
     "https://www.sec.gov/Archives/edgar/data/100517/000110465920073190/tm2022354d3_ex99-1.htm",
     "Executive summary", "Appendix A: United liquidity", 6500),
    ("United Q2 2020 earnings release, July 21, 2020 (Ex. 99.1)",
     "https://www.sec.gov/Archives/edgar/data/100517/000010051720000043/ual06302020erex991.htm",
     "United Airlines Took", "Second-Quarter Highlights", 700),
    ("Delta Air Lines 8-K, Sept 14, 2020",
     "https://www.sec.gov/Archives/edgar/data/27904/000119312520244688/d27099d8k.htm",
     "Effect of COVID-19 on SkyMiles", "The CARES Act", 300),
]


def fetch(url: str) -> str:
    CACHE.mkdir(parents=True, exist_ok=True)
    f = CACHE / url.rsplit("/", 1)[-1]
    if not f.exists():
        req = urllib.request.Request(url, headers={"User-Agent": UA})
        with urllib.request.urlopen(req, timeout=60) as r:
            f.write_bytes(r.read())
    t = f.read_text(errors="ignore")
    t = re.sub(r"(?is)<(script|style).*?</\1>", "", t)
    t = html.unescape(re.sub(r"<[^>]+>", " ", t))
    return re.sub(r"\s+", " ", t)


def excerpt(text: str, start: str, end: str, max_words: int) -> str:
    i = text.find(start)
    j = text.find(end, i + 1) if i >= 0 else -1
    body = text[i if i >= 0 else 0: j if j > i else None]
    words = body.split()
    return " ".join(words[:max_words]) + (" ..." if len(words) > max_words else "")


def factbase() -> str:
    fb = (ROOT / "docs/research/episodes/airline_bank_factbase.md").read_text()
    # the TL;DR critiques an old script line by line: off-topic for writers starting fresh
    return re.sub(r"## TL;DR.*?\n---\n", "", fb, flags=re.S)


def verified_table() -> str:
    """The claim-by-claim fact check of the previous final (script_lab/review.md): every line there was read
    against the filing, so it doubles as a list of facts that are already cleared for air."""
    rv = (HERE.parent / "script_lab" / "review.md").read_text()
    a = rv.find("## (F) Fact-check of `final.txt`")
    b = rv.find("### Captions")
    return rv[a:b if b > a else None].replace("## (F)", "## 1b.").strip()


EDITORIAL = """## 1c. Editorial notes (owner and craft study, 2026-12-17)

- **People in the deal (VERIFIED):** Scott Kirby became United's CEO on May 20, 2020 (8-Ks of 2020-05-12 and
  2020-05-22); the $5.0B commitment letter is dated June 12, 2020, twenty-three days into his tenure. The
  commitment came from Goldman Sachs, Barclays and Morgan Stanley (June 15 8-K). Goldman Sachs was sole
  structuring agent (presentation).
- **NEEDS SOURCE, DO NOT SAY:** that member data stopped being collateral, or that the security interest in
  the member data was released, when the loan was repaid. The 10-K says the debt was "fully repaid"; it says
  nothing we have read about releasing the collateral.
- **DO NOT SAY:** that lenders accessed, read or used member data. Nothing we have read says so either way;
  if it is mentioned, say exactly that.
- **Saturation:** "airlines are really banks" and "miles worth more than the airline" are taken (Wendover,
  How Airlines Quietly Became Banks, 7.4M views; 10+ recent low-effort copies). The unclaimed story is the
  2020 loan itself: the Cayman company holding MileagePlus's rights, members' data pledged as collateral, the
  daily cash sweep, and the copycat loans of about $26B."""


def main() -> None:
    parts = ["# Dossier: US airline loyalty programs as collateral (2020-2021)", "",
             "Part 1 is the research desk's fact base (confidence labels, safe-to-say and DO NOT SAY lists). "
             "Part 2 is verbatim text from the filings, for quotes and texture; where Part 2 is ambiguous, Part 1's "
             "reading wins.", "", "# PART 1: FACT BASE", "", factbase(), "", verified_table(), "", EDITORIAL, "",
             "# PART 2: VERBATIM FILING EXCERPTS", ""]
    for label, url, a, b, n in EXCERPTS:
        parts += [f"## {label}", f"Source: {url}", "", excerpt(fetch(url), a, b, n), ""]
    out = HERE / "dossier.md"
    out.write_text("\n".join(parts))
    print(out.relative_to(ROOT), len(out.read_text().split()), "words")


if __name__ == "__main__":
    main()
