# Hard-check report

**FAIL**: 23 hard problems, 8 advisories

| Check | Result | Hard | Advice |
|---|---|---|---|
| loops | FAIL | 7 | 0 |
| causality | pass | 0 | 0 |
| plants | FAIL | 2 | 0 |
| embargo | pass | 0 | 0 |
| promise | pass | 0 | 0 |
| specificity | pass | 0 | 0 |
| numbers | FAIL | 6 | 6 |
| protagonist | pass | 0 | 0 |
| scenes | FAIL | 1 | 0 |
| honesty | pass | 0 | 1 |
| narration | pass | 0 | 0 |
| template | pass | 0 | 0 |
| visual | FAIL | 4 | 0 |
| lint | FAIL | 2 | 1 |
| form | FAIL | 1 | 0 |
| facts | pass | 0 | 0 |

## Problems
- HARD loops: [P35.s4 15:04] nothing open for 33 s
- HARD loops: no new or raised question between 1:19 and 3:12 (113 s; max 60)
- HARD loops: no new or raised question between 7:17 and 8:45 (88 s; max 60)
- HARD loops: no new or raised question between 10:40 and 11:45 (65 s; max 60)
- HARD loops: no new or raised question between 12:51 and 14:04 (73 s; max 60)
- HARD loops: no new or raised question between 14:04 and 15:04 (60 s; max 60)
- HARD loops: the central question L1 closes at 12:47, before 85% (13:00)
- HARD plants: [P10.s4 3:31] the plant for R3 does not say its anchor 'smarter'
- HARD plants: [P32.s2 13:16] 'Chapter' first appears at its own payoff after the midpoint (reveal R5 is unplanted)
- advice numbers: [P11.s3 3:46] headline figure 'million' has no body (convert it within two sentences: per day, per person, against something known)
- HARD numbers: [P13.s3 4:50] 3 figures in one sentence (thirty million, four thousand, twenty-one)
- HARD numbers: [P14.s3 5:20] 2 figures in one sentence (three, million)
- advice numbers: [P14.s3 5:20] headline figure 'million' has no body (convert it within two sentences: per day, per person, against something known)
- HARD numbers: [P14.s7 5:37] 2 figures in one sentence (million, fifteen thousand)
- HARD numbers: [P18.s2 7:12] 2 figures in one sentence (four, three thousand and nine)
- advice numbers: [P29.s5 12:20] headline figure 'thirty million' has no body (convert it within two sentences: per day, per person, against something known)
- HARD numbers: [P34.s2 14:10] 2 figures in one sentence (forty, hundred and fifteen million)
- advice numbers: [P34.s2 14:10] headline figure 'hundred and fifteen million' has no body (convert it within two sentences: per day, per person, against something known)
- advice numbers: [P34.s3 14:16] headline figure 'ten billion' has no body (convert it within two sentences: per day, per person, against something known)
- advice numbers: [P35.s4 15:04] headline figure 'ten billion' has no body (convert it within two sentences: per day, per person, against something known)
- HARD numbers: [P13.s2 4:48] 4 spoken figures within 20 s (max 3): number fog
- HARD scenes: [P08.s1 2:40] paragraph labelled as a scene has no person, place or object from the set pieces in it
- advice honesty: no honesty clause: one, where the evidence is weakest, buys trust
- HARD visual: [P09.s2 2:59] 13 s without a visual change
- HARD visual: [P16.s4 6:39] 12 s without a visual change
- HARD visual: [P20.s3 8:23] 12 s without a visual change
- HARD visual: [P35.s4 15:04] 14 s without a visual change
- HARD lint: contrastive_negation: 2 (max 1): 'It wasn't X. It was Y.' is the most recognisable machine-written cadence
- HARD lint: then_chain: 4 (max 1): chronology standing in for causality ('and then' beats)
- advice lint: mean sentence length 14.1 outside 9-14
- HARD form: 2372 words (15.3 min) outside the format band 1300-1700

## Metrics
```
loops:
  opened: 10
  closed: 9
  max_active: 4
  opened_first_90s: 4
causality:
  paragraphs: 35
  chronology_openers: 1
  meanwhile: 1
  but: 13
  therefore: 20
plants:
  reveals: 5
  suspense: 4
specificity:
  concrete_per_100: 15.4
  abstract_per_100: 0.0
  min_150w_window: 11.2
numbers:
  figures: 49
  max_per_20s: 4
protagonist:
  mentions: 42
  longest_absence_s: 82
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
    OBJECT: 167
    SPINE: 9
lint:
  sentences: 168
  words: 2372
  minutes: 15.3
  mean: 14.1
  stdev: 7.6
  long_sentences: 32
  max_fragment_run: 1
  max_adjacent_questions: 1
  questions_per_min: 0.39
form:
  words: 2372
  minutes: 15.3
  sentences: 176
facts:
  uncited_figures_or_quotes: 0
```