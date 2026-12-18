# Acceptance run: "how cash payers fund card rewards" (HOUSE_CRAFT §6, candidate #2)

Stages 1–3 of the script pipeline (`docs/SCRIPT_PIPELINE.md`), run end to end on one new topic with no hand
edits. Every file here was written by the pipeline. `cassette/` holds the recorded responses; stage 1 replays
from them in `tests/test_script_pipeline.py`.

```
STUDIO_PIPELINE_RECORD=1 PYTHONPATH=. python -m studio.script_engine run \
  --topic "how cash payers fund card rewards" --out examples/pipeline_runs/how_cash_payers_fund_card_rewards \
  --budget 1.32 --caps angle=0.4,script=0.81,factcheck=0.13 --max-rounds 2 --judge-effort low \
  --models examples/pipeline_runs/how_cash_payers_fund_card_rewards/run_models.json
```

## Status today: NEEDS_REPAIR (see `STATUS.md`)

This run predates the follow-up rules. Re-evaluated under them, it would not reach a script:
- **Protagonist gate.** None of the six recorded pitches names a protagonist with a stated consequence, so the
  angle stage would stop (`test_live_acceptance_angle_replay_now_stops_at_the_protagonist_gate` replays it).
- **Coverage gate.** Its 17 facts answer none of the topic's core questions (who pays, how much a cash-paying
  household pays, through what fee), so research would stop before drafting
  (`test_coverage_check_catches_the_live_runs_cash_payer_drift`).
- **Rubric.** The rubric failed (6.83) with no repair, which is now `NEEDS_REPAIR`, not done.

The fact gate result below was produced under the old rules. It would now be both BLOCKED and incomplete:
its search and judge were skipped for budget.

## Spend: $1.27 of OpenRouter, under the $3 cap

| Stage | Calls | USD |
|---|---|---|
| 1 angle | 7 | 0.366 |
| 2 script | 18 | 0.780 |
| 3 fact gate | 3 | 0.126 |
| **total** | 28 | **1.271** |

The shared OpenRouter balance was $2.73 when the run started. Other agents were drawing on it at the same
time, and it reached $0 during stage 3. So the run used cheaper tiers than the defaults (`run_models.json`):
- judges: 3 families at low effort, not 4 at medium;
- generic baseline: `gpt-5.4`, not `gpt-5.5`;
- rubric: one cheap judge (`gemini-3.8-flash`).

It was resumed from checkpoints five times after HTTP 402 refusals and cap stops. Each resume picked up at
the last saved step and paid for nothing twice. One wasted call is counted above: a $0.05 claim extraction
that ran out of output tokens.

## Stage 1: the angle

- **Saturation.** Search found the default story, "cash and debit users subsidise rewards through
  interchange passed into prices". It is told by Vox (1.9M views), CNBC (1.5M), George Kamel, HBS Working
  Knowledge, Kellogg Insight and the Boston Fed papers. Saturated: yes.
- **Candidates and ranking.**
  - Six pitches went to two cross-family judges.
  - The top-ranked one, A6 "Why the Judge Killed Visa's $30 Billion Peace Deal", was searched again, found
    already told, and skipped.
  - **Chosen: A5 "The Points You'll Never Spend Are Funding Someone's First Class"** (score 7.6). It covers
    Amex's 10-K Ultimate Redemption Rate (96%), Jamie Dimon's Sapphire Reserve quarter, and the CFPB's 2024
    rewards report: "the funding chain has a second leg inside the issuer's own books".
- A5 itself was **not** re-searched for prior coverage: the angle cap ran out after A6's check, and the
  decision records it as "unchecked: angle budget spent".
- Details: `angle.md`.

## Stage 2: the script

**Facts** (`facts.md`): 17 facts with source URLs.
- Amex 10-K: the $16.5B Membership Rewards liability, URR 96%, and the WAC/URR wording.
- JPMorgan's 3Q16 10-Q ($200M revenue decline) and a third-party Q4 2016 call transcript.
- The CFPB May 2024 Issue Spotlight.
- A do-not-say list.

All were seen through search excerpts. The proxy refused every direct read.

**Beats** (`beats.md`): one evolving diagram, "The Rewards Ledger", with states S1–S8 and a state per
paragraph. It has a question ladder and a midpoint flip at about 5:15.

**Draft d1** (`final.txt`): 1,461 words, about 9.4 minutes at 155 wpm.
- It opens on a scene: the lie-flat seat.
- "Ninety-six percent" lands within 30 seconds.
- It names the concept (breakage) and keeps an honesty clause: "the record I have seen doesn't say how many
  of those points are lost for good".
- It says aloud that a quote comes from a third-party transcript.

**Blind A/B, d1 vs the generic baseline** (`ab.md`, `ab_runs/d1_vs_generic.json`):
- Gemini 3.1 Pro, Grok 4.7 and Qwen 3.8 Max each judged both orders, with hidden labels.
- **5:0 of 5 valid verdicts.** The sixth was refused by OpenRouter with HTTP 402 and stays recorded as an error.
- d1 also won watch-to-end 5/5.
- d1 won on the first round, so the revise loop did not run.

| Criterion | d1 vs generic |
|---|---|
| hook | 5-0 |
| value per minute | 5-0 |
| entertaining | 5-0 |
| takeaway | 5-0 |
| ear | 4-1 |
| trust | 4-1 |

| Predicted keep | 30 s | 2 min | 5 min |
|---|---|---|---|
| d1 | 83 | 69 | 53 |
| generic | 62 | 46 | 31 |

**House lint:** no hard problems, and no repair was needed. One advisory: the mean sentence length is 15.5,
above the 9–14 target.

**House rubric:** one judge, `gemini-3.8-flash`, scored **6.83, which fails** the 7.5 bar.
- Weakest dimensions: people_stakes 5.0, turns 5.5.
- Exits per 3 min: 1.8.
- The one rubric-repair pass did not run, because the script cap was spent.

## Stage 3: the fact gate. Lock: BLOCKED

Claims: 82 extracted. The quote shown on screen ("the card had promised miles that never expire", from
the CFPB report) is a lock blocker: **UNVERIFIABLE-HERE**. Reading `files.consumerfinance.gov` would settle it.

| Status | Count |
|---|---|
| VERIFIED-PRIMARY | 1 |
| UNVERIFIABLE-HERE | 81 |
| CONTRADICTED | 0 |

**The one primary verification.** "$16.5 billion Membership Rewards liability at the end of 2025" was read
directly in Amex's FY2025 10-K on www.sec.gov. The pipeline found the filing through EDGAR's submissions API.

**Refused by the network proxy** (recorded in `network.json`; no mirrors were tried):
- `d18rn0p25nwr6d.cloudfront.net` (Amex's IR copies of the 10-K)
- `www.consumerfinance.gov` and `files.consumerfinance.gov`
- `www.jpmorganchase.com`
- `goodmoat.com`
- `www.americanexpress.com`

**Not run, because the stage cap and then the account balance ran out:**
- The batched search verification.
- The evidence judge. Statuses therefore come from the code rules alone, which only move a claim up on
  evidence the code can prove.
- No fixes were needed or applied (`script_fixes.md`), so `final.txt` equals `script_final.txt`.

## How it compares with the hand-made ep02 script (honest)

**Where it holds up.**
- It beat a competent generic baseline as decisively as ep02 did: 5:0 here against 8:0. The predicted
  retention gap is the same size (5-minute keep 53 vs 31 here; 59 vs 37 for ep02).
- Unlike ep02 it won on trust too (4-1, where ep02 lost trust 0-6). It kept honesty clauses and attributed
  its weaker sources aloud.
- The craft basics are there: a scene open, a named concept, an evolving diagram, a description rather
  than advice.

**Where it is clearly weaker than ep02.**
1. **No person under pressure.**
   - ep02 has Rothstein, Vroom, Crandall, a judge and a contract paragraph. This script has a ledger, a
     brief Jamie Dimon, and anonymous CFPB complainants.
   - The rubric's weakest dimension is people_stakes (5.0), and its total is 6.83 (fail) against ep02's 8.17 (pass).
   - The angle stage caused this: the people rule is weighted, not enforced. A1, "The Hair Salon That Took
     Credit Card Prices to the Supreme Court", was person-led and scored only 0.14 lower.
2. **It drifts off the topic's own question.**
   - It names "cash payers fund rewards" as leg one, then spends its time on breakage.
   - Research followed the angle brief, so the facts file has none of the cash-payer numbers, such as the
     Boston Fed's $149 a year per cash household.
3. **Its evidence base is thin.** ep02's hand fact check reached VERIFIED-SECONDARY on most priority items
   through repeated searches. Here, 81 of 82 claims are UNVERIFIABLE-HERE, for two reasons:
   - every source host was refused;
   - the money for search and the judge was gone.

   The lock is correctly BLOCKED.
4. **Weaker judges, and only one round.** The judges were cheaper than ep02's and ran at low effort, with 5
   valid verdicts instead of 8. The loop never had to iterate, so the revise path is proven only by the
   mocked tests, not live.

**To finish this script:**
- Allow `files.consumerfinance.gov`, `www.consumerfinance.gov` and `d18rn0p25nwr6d.cloudfront.net` (or rely on
  www.sec.gov for Amex).
- Top up the OpenRouter balance, then rerun `python -m studio.factcheck --out <this dir>` with a factcheck
  cap of about $0.5. The checkpoints keep the claims and plan.
- Separately, rerun `script` with `--polish 1` and a rubric repair budget.
