# Script Engine v2: Wall Street Got a Daily Sweep. Flyers Got 'Full Discretion.'

Craft rules: house_craft.yaml. Writer: anthropic/claude-opus-5.5. Spend: $9.02 (cap $10.00).

| file | what |
|---|---|
| `angles.md` | angles, rubric and pairwise tournament |
| `story_bible.md` | the contract: question, characters, turns, loops, takeaway, motifs, visual idea per act |
| `drafts/` | the draft and each punch-up pass (marked-up), with change notes |
| `hook_tournament.md` | alternative cold opens and the panel vote |
| `panel.md` | the bored-viewer panel: predicted retention per round |
| `facts.md` | every claim mapped to the dossier |
| `final.txt` / `final_display.txt` | spoken (numbers in words) / captions (numerals), same sentences |
| `final_marked.txt` | the final with loop/turn markers and picture cues, for the visual treatment |
| `ab.md` | blind A/B against the previous final |
| `diagnostics.md` | rhythm, loops, re-hook clock, figures, measured in code after each stage |
| `state/`, `costs.jsonl` | every model output and every call's cost |

## Runtime
11.0 min planned. There are seven genuine turns, and each one needs a document read and translated on screen: the liability line, the pandemic cash paradox, the lender's cage, 'full discretion', the waterfall midpoint, the program's own constraint, and the final balance. At 160 wpm, eleven minutes is about 1,760 words. That is enough room for two named sides (Kirby and the syndicate, the member), a fair hearing for dynamic pricing, and an industry beat. It clears the eight-minute mid-roll line without padding. At fourteen minutes the mechanism would start repeating and Marcus would leave. At nine, the program's argument gets cut, and Priya and Luis would call the piece one-sided. Five acts run two to two and a half minutes each. Mid-rolls sit at the act 2/3 seam (4:15) and the act 4/5 seam (8:30), both on buttons.

Final: 1586 words, ~10:14 (estimated; estimate: 1586 words at 160 wpm + 38 paragraph pauses of 0.5s).

## Hook (first ~30 s)
> In the summer of twenty twenty, United Airlines owed money to two very different creditors. The first was its banks, led by Goldman Sachs, Barclays and Morgan Stanley. They got a sentence. Every dollar the frequent flyer program took in would be "swept daily into a segregated collection account," with them first in line. Think of it as a cage around the money. The second creditor was more than a hundred million people. They got two words: "full discretion." Call

## Panel
- round 0: predicted end retention 10%, 3 failing chunks
- round 1: predicted end retention 12%, 3 failing chunks

## Facts
contradicted 3, derived 6, inference 20, supported 70, unsupported 1

## House lint (hard gate)
clean

## Editor's rubric (house critic_rubric)
- round 0: weighted 8.66 (pass), weakest people_stakes
- round 1: weighted 8.1 (pass), weakest people_stakes

## Blind A/B (see `ab.md`)
- round 0: new 0 : old 3
- round 1: new 0 : old 3

## Spend by stage
- angles: $2.44
- draft: $1.66
- facts: $1.57
- pass: $1.11
- bible: $1.09
- panel: $0.26
- abrevise: $0.23
- ab: $0.20
- rewrite: $0.14
- hook: $0.14
- display: $0.08
- lint: $0.07
- rubric: $0.03

## Notes
- panel: kept the version scored in round 0 (end retention 0.101, 3 failing chunks)
- display sentence 115 fell back to the spoken text
- display sentence 100 fell back to the spoken text
- A/B revision 1 replaced the final (new 0 : old 3); its fact gate is revisions/r1_facts.md (facts.md and panel.md describe revisions/r0_final.txt); ties go to the revision, which answers the judges
