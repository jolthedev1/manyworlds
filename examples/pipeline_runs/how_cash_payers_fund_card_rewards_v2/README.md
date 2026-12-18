# Live re-run v2: "how cash payers fund card rewards", with the new gates

**Final status: NEEDS_REPAIR (stage 2).** The house rubric failed at 6.58. The mandatory repair pass did not
improve it (6.57), so the run stopped before the fact gate, as designed.

**Spend: $1.49 of OpenRouter** (angle $0.30, script $1.19, fact gate $0). The coordinator set a hard limit of
$1.50 for this run because the credit is shared. It ran with the default models: an Opus-class author; four
blind judges from four model families; two rubric judges.

```
STUDIO_PIPELINE_RECORD=1 PYTHONPATH=. python -m studio.script_engine run \
  --topic "how cash payers fund card rewards" --out examples/pipeline_runs/how_cash_payers_fund_card_rewards_v2 --budget 3
```

The run took three passes in this directory. All three were resumed from the checkpoints, under one cost ledger.
The preflight passed each time (`preflight.jsonl`: the account held $14.80, then $13.76, then $12.87). Each
pass needed at most $3.00.

1. **Pass 1 stopped at stage 1 with NEEDS_REPAIR: "every checked angle is already told".** This was a
   calibration defect in the platform, not a real saturation finding. The "is it taken?" search counted
   Chime's own S-1 filing and news of the Illinois lawsuit as pieces that "tell" the angle.
   - Fix: each piece the search finds is now classified by kind. Only a video, explainer, feature or podcast
     that tells the story takes an angle; news and primary documents are sources.
   - Test: `test_news_and_primary_documents_do_not_make_an_angle_taken`.
   - The pass-1 checks and status are kept in `first_attempt/`.
2. **Pass 2 stopped in stage 2 with NEEDS_REPAIR: "topic question Q4 is answered by no fact".** This was a
   false negative in the coverage check. Fact F27 says "highest for the lowest-income cohort and lowest for
   the highest-income cohort ... raises retail prices", but the anchor "low-income" didn't match
   "lowest-income".
   - Fix: anchor words now match their inflections.
   - Test: `test_anchor_terms_match_inflections`.
   - The pass-2 coverage table and status are in `first_attempt/`.
3. **Pass 3 ran stage 2 to the end:** NEEDS_REPAIR on the rubric (below).

## The gates

**Protagonist gate: it behaved as specified, but that wasn't enough.**
- Every pitch named a protagonist and a consequence. The judges rejected A6 (Reserve Bank of Australia:
  "judges found no real stakes").
- The chosen angle was A5, "Walmart Said No to a $5.5 Billion Settlement". Protagonist: Walmart Inc.
  Consequence: billions in potential damages, recorded in its objections in MDL 1720.
- A2 (Illinois swipe-fee law) and A3 (Chime) were taken by an existing YouTube video and an explainer.
- **But Walmart never reached the script.** The script mentions it zero times. Research followed the topic's
  core questions, as the coverage anchoring now requires, and found nothing on the litigation. The beats
  author then dropped the angle: "the facts file contains nothing on Walmart, MDL 1720, Judge Brodie or a
  $5.5B settlement ... the title and thumbnail were changed away from it" (`beats.md`).
- Result: people_stakes scored 5.0 again, the same as v1. The gate checks the pitch; nothing yet checks that
  the protagonist survives into the facts, the beats and the script. That is the clearest remaining weakness.

**Coverage check: correct after the fix.** All four core questions are answered by facts, beats and script
paragraphs (`coverage.md`).

| Question | Facts | Beats | Script paragraphs |
|---|---|---|---|
| Q1: who pays | F03, F06, F16 | P05, P16 | 1, 4, 9, 10, 14, 15 |
| Q2: through what mechanism | F03, F06–F08 | P04, P05 | 3, 4, 15 |
| Q3: how much a cash-paying household pays | F09, F12, F25 | P07, P08 | 6, 7, 9 |
| Q4: the effect on different income groups | F27, F28 | P13 | 12 |

The research found what v1 missed:
- the Boston Fed and ECB-hosted Schuh, Shy and Stavins numbers (the lowest-income household pays, the
  highest-income household receives);
- NBER w35067, "Who Pays for Payments?";
- the Kansas City Fed's 1.42% price pass-through.

It also recorded two conflicts, including two versions of the Boston Fed figures, with safe wording for each.

## Blind A/B against the generic baseline

d1 (1,421 words, about 9.2 minutes) beat the generic script **8:0 on 8 valid verdicts**. Four judges from four
families each read both orders, with labels hidden. It won in round 1.

| Criterion | d1 vs generic |
|---|---|
| Hook, ear, value per minute, entertaining, takeaway | 8–0 each |
| Trust | 5–1, with 2 ties |
| Would watch to the end | 8 of 8 |
| Estimated viewers still watching at 30 s / 2 min / 5 min | 84 / 70 / 55 for d1, 67 / 49 / 32 for generic |

## Rubric (two judges: openai/gpt-5.5 and google/gemini-3.1-pro-preview)

**6.58, FAIL.** Pass requires a weighted score of 7.5 or more.

| Dimension | Score |
|---|---|
| click_paid | 8.5 |
| clarity | 8.0 |
| curiosity | 6.5 |
| turns | 6.5 |
| originality | 6.5 |
| payoff | 6.5 |
| specificity | 6.0 |
| voice_humour | 6.0 |
| visual_writeability | 5.5 |
| **people_stakes** | **5.0** |

Estimated exits: 1.9 per 3 minutes.

The repair pass raised specificity to 7.5 and visual_writeability to 7.5. It lowered click_paid, voice and
originality, so the total stayed at 6.57 and the repair was discarded. Lint has one advisory: mean sentence
length 17.1, outside the 9–14 target.

## Fact gate

Not run. The pipeline doesn't pay to fact-check a script that must change. This is correct under the
status rules, but there are no fact-gate statuses to report for v2.

## How it compares

| | ep02 (by hand) | v1 (first pipeline run) | v2 (this run) |
|---|---|---|---|
| Blind test vs generic | 8:0 | 5:0 (5 valid; cheap judges) | **8:0 (8 valid; default judges)** |
| Estimated viewers at 5 min, script vs generic | 59 vs 37 | 53 vs 31 | 55 vs 32 |
| Rubric | 8.17, pass | 6.83, fail (one cheap judge) | 6.58, fail (two strong judges) |
| people_stakes | carried by a named man's story | 5.0 (no protagonist) | 5.0 (protagonist dropped) |
| Answers the topic | yes | no: drifted to unspent points | **yes: all four core questions** |
| Facts | hand-verified | 17, little on cash payers | 28, the cash-payer literature, two conflicts recorded |
| Status | locked by hand | BLOCKED (old rules) | NEEDS_REPAIR (correct) |
| Spend | (hand) | $1.27 | $1.49 |

Honest reading:
- v2 is a better-researched, on-topic explainer than v1, and it beats a competent generic script as clearly
  as ep02 did.
- It is still not an ep02-grade documentary. Both pipeline runs tell a mechanism with no person in it.
- The gates now catch this and refuse to call the script done, which is what they are for. But the
  pipeline can't yet repair it: the one rubric repair pass doesn't create a protagonist the facts lack.
- What would fix it: research that also has to cover the chosen protagonist (protagonist anchors in the
  coverage check), and a gate between beats and draft that the named protagonist carries the story.
- Two of the three passes were stopped by the gates' own calibration errors. Both were fixed with tests.
  That is evidence the gates need more live mileage before they are trusted unattended.
