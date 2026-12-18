# Hard-check report

**FAIL**: 8 hard problems, 7 advisories

| Check | Result | Hard | Advice |
|---|---|---|---|
| loops | FAIL | 3 | 0 |
| causality | pass | 0 | 0 |
| plants | FAIL | 1 | 0 |
| embargo | pass | 0 | 0 |
| promise | pass | 0 | 0 |
| specificity | pass | 0 | 0 |
| numbers | FAIL | 1 | 5 |
| protagonist | FAIL | 1 | 0 |
| scenes | FAIL | 1 | 0 |
| honesty | FAIL | 1 | 0 |
| narration | pass | 0 | 0 |
| template | pass | 0 | 0 |
| visual | pass | 0 | 1 |
| lint | pass | 0 | 1 |
| form | pass | 0 | 0 |
| facts | pass | 0 | 0 |

## Problems
- HARD loops: [P19.s1 6:40] 5 active questions at once (L1, L3, L4, L7, L8); the cap is 4 (park one or close one)
- HARD loops: [P19.s16 7:31] L8 opened twice
- HARD loops: [P31.s5 13:15] nothing open for 22 s
- HARD plants: [P19.s1 6:40] the plant for R3 does not say its anchor 'Vroom'
- advice numbers: [P15.s2 5:24] headline figure 'million' has no body (convert it within two sentences: per day, per person, against something known)
- advice numbers: [P25.s2 10:14] headline figure 'seven million' has no body (convert it within two sentences: per day, per person, against something known)
- advice numbers: [P33.s1 13:43] headline figure 'hundred and fifteen million' has no body (convert it within two sentences: per day, per person, against something known)
- advice numbers: [P33.s2 13:52] headline figure 'ten billion' has no body (convert it within two sentences: per day, per person, against something known)
- advice numbers: [P34.s3 14:13] headline figure 'ten billion' has no body (convert it within two sentences: per day, per person, against something known)
- HARD numbers: [P18.s2 6:15] 4 spoken figures within 20 s (max 3): number fog
- HARD protagonist: Steven Rothstein is absent from 12:32 to 14:05 (92 s; max 90)
- HARD scenes: 16% of runtime in scene (floor 30%)
- HARD honesty: [P14.s1 5:03] 5 hedges (budget 2); trust lives on screen, not in apologies
- advice visual: [P13.s5 4:52] spine state S2 right pan accumulating trip weights is not in the visual plan
- advice lint: 2 questions in a row

## Metrics
```
loops:
  opened: 13
  closed: 12
  max_active: 5
  opened_first_90s: 5
causality:
  paragraphs: 34
  chronology_openers: 1
  meanwhile: 0
  but: 13
  therefore: 20
plants:
  reveals: 6
  suspense: 5
specificity:
  concrete_per_100: 17.5
  abstract_per_100: 0.0
  min_150w_window: 13.1
numbers:
  figures: 36
  max_per_20s: 4
protagonist:
  mentions: 37
  longest_absence_s: 92
scenes:
  scene_share: 0.163
honesty:
  hedges: 5
template:
  shared_5grams:
    ep01: 0
    pipeline_cash_payers: 0
  fingerprint:
    open: Open ON THE PROTAGONIST, in a scene, at the moment the story turns against them.
    midpoint: 'At about 368 s the name is paid. The man the viewer has been rooting for since the check-in desk was booking
      a first-class seat for ''Bag Rothstein'', and he admitted it. This is a reframe: the airline''s review stops looking
      like revenge on a heavy user and starts looking like an argument, and the viewer has to decide whether it is fraud before
      reading the paragraph that settles who decides.'
    ending: 'The O''Hare check-in desk from the opening, same framing, but with no Rothstein and no envelope: an ordinary
      queue, and above it the scale diagram''s second pan, dated 1981, its labels still being rewritten.'
    stake: 'Once, at the midpoint, the viewer holds the judge''s question: a man who paid for a companion seat books it, leaves
      it empty and gives it a made-up name. Is that fraud, or is that the thing he bought?'
visual:
  engines:
    OBJECT: 73
    SPINE: 32
    ARCHIVE: 3
    DOC: 31
    TITLE: 4
    COUNTER: 8
    MAP: 2
    BLACK: 2
    CUTAWAY: 10
    PLATE: 2
    MONTAGE: 1
lint:
  sentences: 161
  words: 2077
  minutes: 13.4
  mean: 12.9
  stdev: 6.8
  long_sentences: 26
  max_fragment_run: 2
  max_adjacent_questions: 2
  questions_per_min: 0.3
form:
  words: 2077
  minutes: 13.4
  sentences: 168
facts:
  uncited_figures_or_quotes: 0
```