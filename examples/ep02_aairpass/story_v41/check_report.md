# Hard-check report

**FAIL**: 1 hard problems, 6 advisories

| Check | Result | Hard | Advice |
|---|---|---|---|
| loops | pass | 0 | 0 |
| causality | pass | 0 | 0 |
| plants | pass | 0 | 0 |
| embargo | pass | 0 | 0 |
| promise | pass | 0 | 0 |
| specificity | pass | 0 | 0 |
| numbers | pass | 0 | 4 |
| protagonist | pass | 0 | 0 |
| scenes | pass | 0 | 0 |
| honesty | pass | 0 | 1 |
| narration | pass | 0 | 0 |
| template | pass | 0 | 0 |
| visual | FAIL | 1 | 0 |
| lint | pass | 0 | 1 |
| form | pass | 0 | 0 |
| facts | pass | 0 | 0 |

## Problems
- advice numbers: [P11.s2 3:47] headline figure 'million' has no body (convert it within two sentences: per day, per person, against something known)
- advice numbers: [P14.s3 5:13] headline figure 'million' has no body (convert it within two sentences: per day, per person, against something known)
- advice numbers: [P34.s3 13:01] headline figure 'hundred and fifteen million' has no body (convert it within two sentences: per day, per person, against something known)
- advice numbers: [P35.s4 13:58] headline figure 'ten billion' has no body (convert it within two sentences: per day, per person, against something known)
- advice honesty: no honesty clause: one, where the evidence is weakest, buys trust
- HARD visual: [P20.s4 8:08] 13 s without a visual change
- advice lint: 0.71 questions a minute (max 0.7)

## Metrics
```
loops:
  opened: 9
  closed: 8
  max_active: 4
  opened_first_90s: 4
causality:
  paragraphs: 35
  chronology_openers: 0
  meanwhile: 1
  but: 13
  therefore: 20
plants:
  reveals: 5
  suspense: 4
specificity:
  concrete_per_100: 16.8
  abstract_per_100: 0.0
  min_150w_window: 15.3
numbers:
  figures: 40
  max_per_20s: 3
protagonist:
  mentions: 42
  longest_absence_s: 65
scenes:
  scene_share: 0.319
honesty:
  hedges: 0
template:
  shared_5grams:
    ep01: 0
    pipeline_cash_payers: 0
  fingerprint:
    open: Open ON THE PROTAGONIST, in a scene, at the moment the story turns against them.
    midpoint: 'At ~420 s: BAG ROTHSTEIN appears in the log. The viewer''s sympathy flips from buyer-wronged to buyer-gaming
      (a reveal that reframes the story).'
    ending: O'Hare check-in again. In the opening a lifetime card meets a counter. In the close, an ordinary queue of AAdvantage
      members with no paragraph twelve in front of them, because their contract never needed one.
    stake: 'Once, in the 1981 position: you have $250,000 in 1981, prime is near nineteen percent, and American offers you
      forever. Do you buy, knowing the airline also gets to read the contract?'
visual:
  engines:
    OBJECT: 162
    SPINE: 9
lint:
  sentences: 163
  words: 2189
  minutes: 14.12
  mean: 13.4
  stdev: 6.9
  long_sentences: 23
  max_fragment_run: 1
  max_adjacent_questions: 1
  questions_per_min: 0.71
form:
  words: 2189
  minutes: 14.12
  sentences: 171
facts:
  uncited_figures_or_quotes: 0
```