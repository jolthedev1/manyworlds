# Hard-check report

**FAIL**: 18 hard problems, 8 advisories

| Check | Result | Hard | Advice |
|---|---|---|---|
| loops | pass | 0 | 0 |
| causality | pass | 0 | 0 |
| plants | FAIL | 2 | 0 |
| embargo | FAIL | 5 | 0 |
| promise | pass | 0 | 0 |
| specificity | pass | 0 | 0 |
| numbers | FAIL | 6 | 7 |
| protagonist | pass | 0 | 0 |
| scenes | FAIL | 3 | 0 |
| honesty | pass | 0 | 1 |
| narration | pass | 0 | 0 |
| template | pass | 0 | 0 |
| visual | pass | 0 | 0 |
| lint | FAIL | 2 | 0 |
| form | pass | 0 | 0 |
| facts | pass | 0 | 0 |

## Problems
- HARD plants: [P09.s4 2:20] the plant for R3 does not say its anchor 'smarter'
- HARD plants: [P29.s3 7:57] 'Chapter' first appears at its own payoff after the midpoint (reveal R5 is unplanted)
- HARD embargo: [P25.s3 6:55] says 'determines' before 7:33 (embargoed: The wording of paragraph 12 ('American determines'))
- HARD embargo: [P18.s2 4:50] says 'junior' before 5:02 (embargoed: Bag Rothstein and the fictitious names)
- HARD embargo: [P14.s4 3:57] says 'smarter' before 4:09 (embargoed: Crandall's 'smarter than we were')
- HARD embargo: [P31.s2 8:22] says 'cayman' before 10:27 (embargoed: AAdvantage change-at-any-time terms and the $10B loan)
- HARD embargo: [P27.s2 7:25] says 'summary judgment' before 8:11 (embargoed: Summary judgment outcome)
- advice numbers: [P01.s4 0:20] headline figure 'thirty million' has no body (convert it within two sentences: per day, per person, against something known)
- HARD numbers: [P05.s4 1:03] 2 figures in one sentence (million, forty-seven thousand)
- HARD numbers: [P06.s3 1:19] 2 figures in one sentence (million, hundred and fifty thousand)
- advice numbers: [P06.s3 1:19] headline figure 'million' has no body (convert it within two sentences: per day, per person, against something known)
- advice numbers: [P08.s1 1:57] headline figure 'million' has no body (convert it within two sentences: per day, per person, against something known)
- HARD numbers: [P12.s2 3:03] 3 figures in one sentence (thirty million, twenty-one, four thousand)
- HARD numbers: [P13.s2 3:19] 3 figures in one sentence (six hundred thousand, three, million)
- advice numbers: [P13.s2 3:19] headline figure 'million' has no body (convert it within two sentences: per day, per person, against something known)
- advice numbers: [P13.s5 3:34] headline figure 'million' has no body (convert it within two sentences: per day, per person, against something known)
- HARD numbers: [P17.s1 4:31] 2 figures in one sentence (four, three thousand and nine)
- advice numbers: [P22.s1 6:08] headline figure 'thirty-eight million' has no body (convert it within two sentences: per day, per person, against something known)
- advice numbers: [P33.s5 9:15] headline figure 'ten billion' has no body (convert it within two sentences: per day, per person, against something known)
- HARD numbers: [P01.s3 0:10] 4 spoken figures within 20 s (max 3): number fog
- HARD scenes: [P11.s1 2:41] paragraph labelled as a scene has no person, place or object from the set pieces in it
- HARD scenes: [P17.s1 4:31] paragraph labelled as a scene has no person, place or object from the set pieces in it
- HARD scenes: [P31.s1 8:21] paragraph labelled as a scene has no person, place or object from the set pieces in it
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
  paragraphs: 33
  chronology_openers: 1
  meanwhile: 0
  but: 11
  therefore: 21
plants:
  reveals: 5
  suspense: 4
specificity:
  concrete_per_100: 18.1
  abstract_per_100: 0.0
  min_150w_window: 20.2
numbers:
  figures: 44
  max_per_20s: 4
protagonist:
  mentions: 36
  longest_absence_s: 63
scenes:
  scene_share: 0.42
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
    OBJECT: 123
    SPINE: 9
lint:
  sentences: 124
  words: 1456
  minutes: 9.39
  mean: 11.7
  stdev: 6.4
  long_sentences: 10
  max_fragment_run: 2
  max_adjacent_questions: 1
  questions_per_min: 0.53
form:
  words: 1456
  minutes: 9.39
  sentences: 132
facts:
  uncited_figures_or_quotes: 0
```