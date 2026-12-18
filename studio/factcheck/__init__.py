"""Stage 3: the fact-check gate (the ep02 pre-lock fact check, as code).

    extract   every claim, number and quote in the script (sentence-indexed; quotes on screen flagged); code adds
              any sentence with a figure or a quotation the model missed
    plan      per claim: the source URLs from the facts file, official series (FRED, SEC EDGAR), a search query
    evidence  direct reads of the named URLs (a refused host is recorded, never routed around), official data
              through studio.verified_data, web search with citations (excerpts, not reads)
    judge     a model of another family than the author weighs the evidence; code then enforces the status rules:
              VERIFIED-PRIMARY    the original document or official data, read here, says it (quotes: verbatim)
              VERIFIED-SECONDARY  two or more independent sources (mirrors of one page count once)
              SNIPPET-ONLY        only search excerpts support it
              CONTRADICTED        a source says otherwise (the correct value is given)
              UNVERIFIABLE-HERE   nothing reachable settles it (the hosts that would are listed)
    fix       minimal edits for contradicted claims (and, by default, high-risk unverifiable ones), applied to the
              spoken and display scripts together; the date-opener cap is re-applied
    gate      lock is blocked while a quote shown on screen is not VERIFIED-PRIMARY or a contradiction stands

    python -m studio.factcheck --out DIR [--script final.txt --display final_display.txt --facts facts.json]
"""

from .gate import FactGate, GateConfig  # noqa: F401
