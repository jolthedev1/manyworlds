# Hard-check report

**FAIL**: 17 hard problems, 5 advisories

| Check | Result | Hard | Advice |
|---|---|---|---|
| loops | pass | 0 | 0 |
| causality | pass | 0 | 0 |
| plants | FAIL | 1 | 0 |
| embargo | FAIL | 5 | 0 |
| promise | pass | 0 | 0 |
| specificity | pass | 0 | 0 |
| numbers | FAIL | 5 | 4 |
| protagonist | pass | 0 | 0 |
| scenes | FAIL | 4 | 0 |
| honesty | pass | 0 | 1 |
| narration | pass | 0 | 0 |
| template | pass | 0 | 0 |
| visual | pass | 0 | 0 |
| lint | FAIL | 2 | 0 |
| form | pass | 0 | 0 |
| facts | pass | 0 | 0 |

## Problems
- HARD plants: [P10.s4 2:45] the plant for R3 does not say its anchor 'smarter'
- HARD embargo: [P26.s3 7:59] says 'determines' before 8:48 (embargoed: The wording of paragraph 12 ('American determines'))
- HARD embargo: [P19.s2 5:33] says 'junior' before 5:52 (embargoed: Bag Rothstein and the fictitious names)
- HARD embargo: [P15.s4 4:36] says 'smarter' before 4:51 (embargoed: Crandall's 'smarter than we were')
- HARD embargo: [P32.s3 10:10] says 'cayman' before 12:11 (embargoed: AAdvantage change-at-any-time terms and the $10B loan)
- HARD embargo: [P28.s2 8:41] says 'summary judgment' before 9:32 (embargoed: Summary judgment outcome)
- HARD numbers: [P06.s1 1:13] 2 figures in one sentence (million, forty-seven thousand)
- advice numbers: [P09.s2 2:19] headline figure 'million' has no body (convert it within two sentences: per day, per person, against something known)
- HARD numbers: [P13.s3 3:32] 3 figures in one sentence (thirty million, twenty-one, four thousand)
- HARD numbers: [P14.s3 3:55] 2 figures in one sentence (three, million)
- advice numbers: [P14.s3 3:55] headline figure 'million' has no body (convert it within two sentences: per day, per person, against something known)
- HARD numbers: [P18.s2 5:13] 2 figures in one sentence (four, three thousand and nine)
- advice numbers: [P23.s1 7:00] headline figure 'thirty-eight million' has no body (convert it within two sentences: per day, per person, against something known)
- advice numbers: [P34.s4 10:48] headline figure 'ten billion' has no body (convert it within two sentences: per day, per person, against something known)
- HARD numbers: [P12.s1 3:09] 4 spoken figures within 20 s (max 3): number fog
- HARD scenes: [P08.s1 2:05] paragraph labelled as a scene has no person, place or object from the set pieces in it
- HARD scenes: [P12.s1 3:09] paragraph labelled as a scene has no person, place or object from the set pieces in it
- HARD scenes: [P18.s1 5:11] paragraph labelled as a scene has no person, place or object from the set pieces in it
- HARD scenes: [P32.s1 10:00] paragraph labelled as a scene has no person, place or object from the set pieces in it
- advice honesty: no honesty clause: one, where the evidence is weakest, buys trust
- HARD lint: contrastive_negation: 2 (max 1): 'It wasn't X. It was Y.' is the most recognisable machine-written cadence
- HARD lint: then_chain: 3 (max 1): chronology standing in for causality ('and then' beats)

## Metrics
```
loops:
  opened: 9
  closed: 8
  max_active: 4
  opened_first_90s: 4
causality:
  paragraphs: 34
  chronology_openers: 2
  meanwhile: 1
  but: 11
  therefore: 21
plants:
  reveals: 5
  suspense: 4
specificity:
  concrete_per_100: 17.7
  abstract_per_100: 0.0
  min_150w_window: 18.0
numbers:
  figures: 43
  max_per_20s: 4
protagonist:
  mentions: 42
  longest_absence_s: 70
scenes:
  scene_share: 0.405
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
    OBJECT: 144
    SPINE: 9
lint:
  sentences: 145
  words: 1700
  minutes: 10.97
  mean: 11.7
  stdev: 6.7
  long_sentences: 16
  max_fragment_run: 2
  max_adjacent_questions: 1
  questions_per_min: 0.46
form:
  words: 1700
  minutes: 10.97
  sentences: 153
facts:
  uncited_figures_or_quotes: 0
```