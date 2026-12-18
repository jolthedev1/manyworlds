# Blind A/B record (ep02 script_lab)

**Setup**
- **Judges:** four model families, none Anthropic (the writer's family): `openai/gpt-5.5`, `google/gemini-3.1-pro-preview`, `x-ai/grok-4.7` and `qwen/qwen3.8-max-0902`.
- **Order:** each judge reads **both orders**, so a full run is 8 verdicts. Labels are hidden ("script 1 / script 2"), and the judge sees only the two texts plus a one-line topic.
- **The owner's criteria:**
  - estimated share still listening at **30 s, 2 min and 5 min**;
  - **which 30 s hooks harder**;
  - **clarity for the ear** (heard once, no rewind);
  - **value per minute** (length-normalised).
- **Further criteria:** entertaining, takeaway (how the business works), trust, which the judge would personally watch to the end, and an overall pick.
- **Files:** harness `ab.py`; raw verdicts with full reasoning and each judge's "first click-away line" in `ab_runs/<tag>.json`; costs in `costs.jsonl`.
- **The baselines:**
  - **generic** (`drafts/generic.txt`, 1,801 words) is a deliberately "competent but generic" explainer. It was written by `openai/gpt-5.5` from the same `facts.md`, told to be accurate, chronological and professional. That makes it a fair baseline rather than a strawman. It even takes our angle, because facts.md states it. It is the same material in the standard register.
  - **d2** is my own second draft.

## Summary

The "keep" columns are the judges' guesses of retention, averaged. Use them for direction only.

| Run | New vs baseline (words) | Overall | Watch to end | Hook | Ear | Value/min | Entertaining | Takeaway | Trust | Keep 30s/2m/5m new | Keep baseline |
|---|---|---|---|---|---|---|---|---|---|---|---|
| R1 | d1 (1,460) vs generic (1,801) | **8:0** | 8/8 | 8-0 | 8-0 | 8-0 | 8-0 | 8-0 | **0-6** (2 tie) | 84 / 71 / 58 | 64 / 49 / 35 |
| R2 | d2 (1,461) vs d1 | **8:0** | 8/8 | 5-0 (3 tie) | 7-1 | 5-0 (3 tie) | 7-0 | 5-1 | 4-0 (4 tie) | 84 / 71 / 59 | 82 / 69 / 57 |
| R3 | d3 (1,451) vs generic | **8:0** | 8/8 | 8-0 | 8-0 | 8-0 | 8-0 | 6-2 | 0-6 (2 tie) | 86 / 74 / 61 | 68 / 53 / 39 |
| R3b | d3 vs d2 | **3:5, lost** | 3/8 | all tie | 3-2 | 1-5 | 4-0 | 0-4 | **0-6** | 83 / 69 / 57 | 83 / 69 / 57 |
| R4 | **d4 = final** (1,487) vs d2 | **10:0** (6 + 4 on retry) | 10/10 | all tie | 7-1 | 8-0 | all tie | 8-0 | 4-0 | 83 / 71 / 58 | 83 / 70 / 56 |
| R4b | **d4 = final** vs generic | **8:0** | 8/8 | 8-0 | 8-0 | 8-0 | 8-0 | 8-0 | **0-6** (2 tie) | 84 / 72 / 59 | 67 / 52 / 37 |
| R5 | d5 (Bag Rothstein open, 1,532) vs d4 | **5:3** (not decisive, not adopted) | 5/8 | 5-3 | 4-3 | 2-3 | 7-1 | 1-1 | 0-2 | 81 / 68 / 56 | 80 / 68 / 56 |

**Final tally for `final.txt`** (d4 plus one wording change, below):
- **vs generic: 8:0.** Every judge, both orders. It wins hook, ear, value per minute, entertainment and takeaway 8-0, with predicted retention at 5 minutes of 59% against 37%.
- **vs my own second draft: 10:0.**

**The late edit.** After R4, one wording change went in: "Five months later, American's parent company…" became "That November, American's parent company…". It removes a repeated "Five months later" and is factually exact (Nov 29, 2011). It was not re-tested.

## Reading it honestly

- **Against generic, it wins decisively on everything except trust, which it loses 0-6 in every run.**
  - The generic script hedges constantly: "sources disagree", "appears to have included", "the record available here does not say", and it explains summary judgment.
  - Judges trust that, then say in the same breath that it "sounds like a legal memo" and that they would leave.
  - The final keeps **two** hedges where they are load-bearing: "Counting the seats, the taxes and the miles … the team estimated", and "what, if anything, changed hands, the record I've seen doesn't say". It also marks the airline figure as "by the airline's own estimate".
  - Matching generic's trust would cost the ear. That is a deliberate trade, recorded rather than hidden.
- **R3 was a real lesson.** d3 cut two things judges had flagged as friction: the textbook label "adverse selection", and the "record I've seen doesn't say" shrug. **It lost 3:5, with trust 0-6 and takeaway 0-4.**
  - The judges' own complaints were wrong about what they valued. The named concept *is* the takeaway for a business channel, and the shrug *is* the trust.
  - d4 restored both and kept d3's good change ("He wasn't the only one" before Vroom).
  - It also turned the static rate-drop paragraph into a before-and-after ("about fifteen thousand a year, not forty-seven"). That won 10:0.
- **The Bag Rothstein open (alt A)** is the best **hook in isolation**: 7 of 8 in the hook-only test below.
  - As a full script, though, it only split 5:3. Grok and Qwen preferred it.
  - GPT and Gemini preferred the O'Hare open, for three reasons:
    1. Bag-first asks the ear to juggle Bag, Steve, the pass and a time-jump before the stakes are grounded.
    2. It spends the midpoint joke in the first 10 seconds.
    3. The judges called it "gimmicky".
  - Kept as alt A; see `alt_opens.md`. It is the strongest candidate for a Shorts cut-down and for thumbnail B.
- **Judge noise.** The same judge flips with order (Gemini in R5; Qwen in R5). Qwen sometimes answers on a 0–1 scale; `ab.py` normalises it. Near-identical drafts (R2, R3b, R4) mostly tie on hook and entertainment, so those runs are decided on ear, takeaway and trust.
- **Rate-limit errors.** Two verdicts in R4 hit HTTP 402 (OpenRouter's credit reservation on a parallel burst) and were re-run as `d4_vs_d2_retry`, 4 verdicts.

## Hook-only test (`open_test.py`, `ab_runs/opens.json`)

The three cold opens (main, alt A, alt B), through the central question, were shuffled per judge. Each of the 4 judges saw 2 shuffles, for 8 rankings.

| Open | Best | Worst | Mean predicted keep at 30 s |
|---|---|---|---|
| Main: O'Hare counter (`final.txt` P01–P04) | 1 | 0 | ~72 |
| **Alt A: "Bag Rothstein didn't exist"** | **7** | 1 | ~77 |
| Alt B: "American borrowed from its customers" | 0 | 7 | ~62 |

## What the judges flagged in the final (first click-away lines, d4 runs)

| Line | Judges | Action |
|---|---|---|
| "By nineteen ninety-three, the prime rate was … six percent" (P15) | GPT ×2 | A spreadsheet lull. Visuals must carry it (S6 dial plus a two-bar comparison). |
| The bankruptcy / case-closure paragraph (P27) | GPT ×2 (in R2) | Shortened to two sentences; the honesty clause was kept (see R3). |
| "Insurers have a name for this: adverse selection" (P09) | Grok ×2 | Kept on purpose: R3 proved removing it costs takeaway and trust. |
| The revenue-integrity maths (P16–P17) | Gemini ×2 | Kept to two numbers ($350K once against about $1M a year). The S7 push-in is what makes it land. |
| The legal reasoning on Texas law (P25) | Qwen | The listener knows he'll lose, so it runs a beat long. A candidate trim for the edit (notes.md). |
| "Somebody at American typed the ninety-three cents." | Grok ×1 | One judge found it showy; four others cited it as a highlight. Kept. |
