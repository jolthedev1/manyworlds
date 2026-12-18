# Writer's notes: ep02 script_lab

One author, no committee. I wrote every draft by hand. Each draft went through the house lint, then through blind cross-family judges, and was revised against what they said and against what they *valued*. The two are not the same thing (see R3 in `ab.md`).

## Files

| File | What it is |
|---|---|
| `final.txt` | Spoken script: 1,486 words, 127 sentences, 32 paragraphs. Numbers are in words; no digits or symbols (checked). |
| `final_display.txt` | The same 127 sentences with numerals. Verified: equal sentence counts under both the `studio.craft` and `studio.script_engine.text` splitters, and every sentence pair aligns under `studio.captions.time_display_words` (0 failures). |
| `facts.md` | The fact base: 42 facts with source URLs and status labels, the saturation check, the do-not-say list, and a sentence-by-sentence claim map for `final.txt`. |
| `beats.md` | Beat sheet with timestamps, the **Forever Scale** spine (S1–S9), Stage scene per beat, and the turn, humour and audio clocks. |
| `alt_opens.md` | Two alternative cold opens with blind hook-test results. |
| `ab.md` | Blind A/B record. `ab_runs/` holds the raw verdicts; `ab.py` is the harness; `open_test.py` the hook test; `rubric.py` the house rubric scoring. |
| `visuals.md` | Per-beat Stage component, licensed-photo search briefs, plates and spine state; 3 thumbnails; 5 titles. |
| `drafts/` | d1–d5, the generic baseline (`generic.txt`, made by `make_generic.py`), and the three opens. |
| `costs.jsonl` | Every OpenRouter call. |

## Topic and angle

**Topic: kept candidate #1 (the AAirpass).** I checked the others in HOUSE_CRAFT §6 against it:
- **#2 ("every time you pay cash…")** is a sequel to ep01's mechanism, with no person in it. It fails the people rule.
- **#3, #13 (1907, 1933)** are better art fits but break the airline/cards audience continuity that ep01 built.
- **#1** has the strongest person-led story, and it has a primary document. The federal opinion in *Rothstein v. American Airlines* (N.D. Ill. 2011) is our moat.

**Saturation check: it fails the premise test**, so I took an explicit "what they missed" angle.
- Half as Interesting has about 6.3M views (2019) on "A Terrible Mistake", and there is a cluster of Shorts.
- Every version I could find tells it as *dumb airline, clever flyer, $21 million*. Detail is in `facts.md`, "Market".

The angle has three legs; none of the existing coverage I found uses them:
1. **The pass was a loan.** In a 19% prime-rate year, selling forever for cash today was cheap money. When rates fell to 6% and the buyers turned out to be the people who'd fly most (adverse selection, which Crandall admits on the record), it became a loan repaying about three times its principal every year.
2. **The court record.** Two documents carry the story:
   - Paragraph 12, "if American determines";
   - "Bag Rothstein", the April 2004 warning, Texas law, and "the paper won".

   The midpoint reveal is that American couldn't reprice, cap or wait out the promise, so "it read the contract". The latch was in the diagram from the first frame.
3. **The other 1981 promise.** AAdvantage launched the same year with the opposite contract ("may change at any time"). It later became $10B of collateral, which is ep01. This turns a famous anecdote into a lesson about how loyalty promises are *built*:

   > The price is what you pay up front. The value is whatever the way out allows.

   That is a description of contracts, not advice. The narrator never tells anyone what to do with their miles.

## The question ladder

| Step | The viewer wants to know | Answered by |
|---|---|---|
| L1, central (0:45, closes 7:48) | How do you take forever back? | 1981 cash → loan → adverse selection → rates fall → $1M/yr → "it read the contract" → Bag Rothstein → ¶12 → the judge → the paper won |
| L2, stake (0:52, closes 8:01–9:35) | What's "the other promise, the one you probably hold"? | AAdvantage, same year, opposite contract → $10B collateral → "That one doesn't need a letter." |
| Midpoint (5:30, 57%) | — | Flip: the viewer has spent five minutes watching the airline trapped by its own promise. The way out was in the contract all along, and it's one the airline gets to trigger. |

L2 stays open for about 7 minutes, longer than the house `close_loop_within_s: 300`. I left it that way on purpose: it is the payoff loop, and it is re-armed at 4:31 by the revenue-integrity turn. If the retention curve sags at 6–7 min, the fix is a one-line re-plant around P21 ("Hold on to that word, determines.").

## Lint and rubric

**`studio.craft.lint(final.txt)`: 0 problems.**

| Measure | Value |
|---|---|
| Sentences | 127 |
| Mean words per sentence | 11.7 (target 9–14) |
| Stdev | 7.0 (min 5) |
| Long sentences | 16 |
| Max fragment run | 2 |
| Adjacent questions | 1 |
| Questions per minute | 0.11 |

- **Banned phrases:** none.
- **Pattern hits:** `not_x_not_y` once, on purpose ("Not a judge, and not an arbitrator. American."); date openers 3, at the cap.

**`studio.craft.rubric_total`: 8.17, passed** (weighted minimum 7.5).
- The scores are the mean of two non-Anthropic judges (GPT-5.5, Gemini 3.1 Pro) against the house `critic_rubric`; see `ab_runs/rubric.json`.

| Dimension | Score |
|---|---|
| click_paid | 9.5 |
| specificity | 9.0 |
| clarity | 8.5 |
| payoff | 8.5 |
| curiosity | 8.0 |
| turns | 8.0 |
| voice_humour | 8.0 |
| people_stakes | 7.5 |
| visual_writeability | 7.5 |
| **originality** | **7.0 (weakest)** |

- **Exits per 3 min:** 0.6.
- **Originality.** Both judges, as Marcus/Luis personas, flagged "seen it" on the famous topic. This is the cost of a saturated premise; the angle mitigates it but can't erase it.
- **Runtime error.** GPT's notes put runtime at "16 minutes", which is wrong: 1,486 words at 155 wpm is 9.6 min.

## Runtime

| Rate | Runtime |
|---|---|
| 155 wpm | about 9:35 |
| 155 wpm, with planned silences (~2.5 s) | about 9:40 |
| 160 wpm (house rate) | about 9:17 |

It clears the 8-minute mid-roll line. Candidate mid-roll points:
- after "Those were for life." (about 4:06);
- optionally after P27 (about 8:01).

## Blind A/B (short version; full detail in ab.md)

- **Final vs the generic baseline:** 8:0. Every judge, both orders, wins hook, ear, value per minute, entertainment and takeaway 8-0. It **loses trust 0-6**, because the generic hedges everything.
- **Final vs my own second draft:** 10:0.
- **d3 lost to d2, 3:5.** It cut "adverse selection" and the "record I've seen doesn't say" line. That cost takeaway and trust, so both are back.
- **The Bag Rothstein open won the hook-only test 7/8**, but only 5:3 as a full script, so it is kept as alt A.

## Known weak spots (honest)

1. **P14–P15, 3:48–4:31: the price-rise and rate-drop stretch.** This is the weakest section.
   - It is the one place the story goes macro: $600K, $1M, 6%, $15K against $47K. Four figures in about 40 s is over the house limit of three per 20 s spread.
   - GPT flagged it twice as the first click-away; the rubric judges marked Dana's NUMBER_FOG here.
   - The Forever Scale (S5 price tag, S6 dial and beam tip) must carry it.
   - **First cut if the read drags:** "At that rate, borrowing the same quarter of a million would have cost about fifteen thousand a year, not forty-seven."
2. **P25 (the ruling), 7:09–7:38.** The viewer already knows Rothstein loses, so the Texas-law sentence runs a beat long (Qwen). Keep the sentence, cut nothing factual, and let the latch-stamp animation do the work.
3. **Trust vs generic.** A judge-level, not audience-level, loss. The two remaining hedges are where the claims are weakest (the $1M estimate, the 2012 settlement).
4. **Verification debt.** Because of the network limits, **every quote and the $233,509.93 figure were verified through search excerpts, not the original pages.** Before lock, open S-OP (Doc 95), S-LAT and the current aa.com terms, and check F06, F16, F19, F27, F28 and F40 word for word. The script is written so that a paraphrase there changes only the on-screen `doc_quote`, not the narration. ¶12 and the terms line are introduced with "As the court describes it" and "Members are told", not as verbatim quotes.

## Proposed studio/renderer improvements (not done; out of scope per instructions)

1. **`renderer/src/kit/stage/ForeverScale.tsx`.** A second evolving-diagram component, a balance scale with:
   - pans and stack tokens;
   - a pillar dial;
   - a chain with a latch or dial;
   - `state` / `from_state` S1–S9;
   - a `twin` copy for S9.

   It should share the token and sync plumbing of `MoneyPipe.tsx`. Better still, factor a generic `SpineDiagram` base out of MoneyPipe, so each episode's spine is a state table, not a new component.
2. **`studio/craft/house_craft.yaml`.** Add `payoff_loop_exempt: true` (or a per-loop `close_by_s`) so a deliberate payoff loop like L2 isn't flagged by the 300 s rule.
3. **`studio/script_engine` A/B judge.** The R3 result suggests the judges' "click-away" notes over-penalise named concepts and honesty clauses that the same judges reward in trust and takeaway. The engine's punch-up passes should not blindly cut what judges flag as friction. Re-test before removing a hedge or a term.
4. **Normalise judge outputs.** Qwen returns 0–1 on 0–100 fields; `ab.py` here normalises it. The engine's `Verdict` handling could do the same.
5. **Saturation-check helper.** Web-search-only discovery worked, but page fetches to Justia, LA Times, NPR and FRED were blocked in this session. Allowlisting `law.justia.com`, `docs.justia.com`, `www.courtlistener.com`, `fred.stlouisfed.org` and `www.latimes.com` in the research environment would let the fact gate check quotes verbatim.

## Spend

- **OpenRouter:** $2.56 of the $4 cap, over 70 calls (`costs.jsonl`).
- **Breakdown:**

  | Item | Cost |
  |---|---|
  | Generic baseline write | $0.11 |
  | A/B verdicts (8 runs plus 1 retry) | $2.26 |
  | Hook test | $0.09 |
  | Rubric | $0.10 |

- No YouTube downloads and no video or transcript access. Pages were read only through web-search excerpts.
