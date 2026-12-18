# Hard-check report

**FAIL**: 17 hard problems, 6 advisories

| Check | Result | Hard | Advice |
|---|---|---|---|
| loops | pass | 0 | 0 |
| causality | pass | 0 | 0 |
| plants | FAIL | 2 | 0 |
| embargo | FAIL | 5 | 0 |
| promise | pass | 0 | 0 |
| specificity | pass | 0 | 0 |
| numbers | FAIL | 6 | 4 |
| protagonist | pass | 0 | 0 |
| scenes | FAIL | 2 | 0 |
| honesty | pass | 0 | 1 |
| narration | pass | 0 | 0 |
| template | pass | 0 | 0 |
| visual | pass | 0 | 0 |
| lint | FAIL | 2 | 1 |
| form | pass | 0 | 0 |
| facts | pass | 0 | 0 |

## Problems
- HARD plants: [P08.s4 2:06] the plant for R3 does not say its anchor 'smarter'
- HARD plants: [P26.s2 7:37] 'Chapter' first appears at its own payoff after the midpoint (reveal R5 is unplanted)
- HARD embargo: [P23.s3 6:37] says 'determines' before 7:21 (embargoed: The wording of paragraph 12 ('American determines'))
- HARD embargo: [P17.s2 4:36] says 'junior' before 4:54 (embargoed: Bag Rothstein and the fictitious names)
- HARD embargo: [P13.s4 3:46] says 'smarter' before 4:03 (embargoed: Crandall's 'smarter than we were')
- HARD embargo: [P28.s2 8:06] says 'cayman' before 10:11 (embargoed: AAdvantage change-at-any-time terms and the $10B loan)
- HARD embargo: [P25.s2 7:07] says 'summary judgment' before 7:58 (embargoed: Summary judgment outcome)
- HARD numbers: [P03.s2 0:38] 2 figures in one sentence (three, twelve)
- HARD numbers: [P05.s5 1:10] 2 figures in one sentence (million, forty-seven thousand)
- advice numbers: [P06.s2 1:18] headline figure 'million' has no body (convert it within two sentences: per day, per person, against something known)
- HARD numbers: [P12.s2 3:05] 3 figures in one sentence (six hundred thousand, three, million)
- advice numbers: [P12.s2 3:05] headline figure 'million' has no body (convert it within two sentences: per day, per person, against something known)
- HARD numbers: [P12.s5 3:20] 3 figures in one sentence (million, forty-seven thousand, fifteen)
- HARD numbers: [P16.s1 4:16] 2 figures in one sentence (four, three thousand and nine)
- advice numbers: [P20.s3 5:57] headline figure 'thirty-eight million' has no body (convert it within two sentences: per day, per person, against something known)
- advice numbers: [P30.s4 9:01] headline figure 'ten billion' has no body (convert it within two sentences: per day, per person, against something known)
- HARD numbers: [P01.s4 0:17] 4 spoken figures within 20 s (max 3): number fog
- HARD scenes: [P10.s1 2:26] paragraph labelled as a scene has no person, place or object from the set pieces in it
- HARD scenes: [P16.s1 4:16] paragraph labelled as a scene has no person, place or object from the set pieces in it
- advice honesty: no honesty clause: one, where the evidence is weakest, buys trust
- HARD lint: contrastive_negation: 2 (max 1): 'It wasn't X. It was Y.' is the most recognisable machine-written cadence
- HARD lint: then_chain: 4 (max 1): chronology standing in for causality ('and then' beats)
- advice lint: too few long, rolling sentences

## Metrics
```
loops:
  opened: 9
  closed: 8
  max_active: 4
  opened_first_90s: 4
causality:
  paragraphs: 30
  chronology_openers: 1
  meanwhile: 0
  but: 11
  therefore: 18
plants:
  reveals: 5
  suspense: 4
specificity:
  concrete_per_100: 18.4
  abstract_per_100: 0.0
  min_150w_window: 16.9
numbers:
  figures: 41
  max_per_20s: 4
protagonist:
  mentions: 37
  longest_absence_s: 66
scenes:
  scene_share: 0.443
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
    OBJECT: 113
    SPINE: 9
lint:
  sentences: 115
  words: 1416
  minutes: 9.14
  mean: 12.3
  stdev: 5.9
  long_sentences: 8
  max_fragment_run: 1
  max_adjacent_questions: 1
  questions_per_min: 0.11
form:
  words: 1416
  minutes: 9.14
  sentences: 122
facts:
  uncited_figures_or_quotes: 0
```