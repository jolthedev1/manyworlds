# Story Engine v4.1 dry run on ep02 (recorded answers only; $0)

Run status: **BUDGET_EXHAUSTED** at stage `draft`: ['no recording for draft.author (dry run: nothing is paid for)']

Calls answered from recordings: 110; missing recordings: ['draft.author']

## Run log (v4.1)

- carry-through ok at research
- rules: 26 hard fact rules, 33 regexes
- carry-through ok at research
- carry-through ok at material
- budget: $0.10 unspent in material rolls into revision (now $1.95)
- qualified judges: ['openai/gpt-6.2-sol', 'google/gemini-4-hydrogen', 'qwen/qwen4-max', 'anthropic/claude-sonnet-5.5']
- budget: $0.45 unspent in qualify rolls into revision (now $2.40)
- architecture: protagonist (remaining code problems: ['Q1: names no scene to open in (time, place, person, action)', 'Q2: names no scene to open in (time, place, person, action)', 'Q3: names no scene to open in (time, place, person, action)', 'Q4: names no scene to open in (time, place, person, action)', 'Q5: names no scene to open in (time, place, person, action)', 'Q6: names no scene to open in (time, place, person, action)', 'Q7: names no scene to open in (time, place, person, action)'])
- carry-through ok at architecture
- budget: $1.40 unspent in architect rolls into revision (now $3.80)
- hook moonshotai0 dropped: ['digits']
- hook moonshotai4 dropped: ['digits']
- hook moonshotai5 dropped: ['digits']
- budget: $1.50 unspent in moments rolls into revision (now $5.30)
- budget: $5.30 reserved for revision (two passes need $1.02)

## Harm check on the v4 final script (first-draft rules: standing issues become notes)

**OK**
- standing: hedges: 5 (budget 2)
- metrics: {'words': 2077, 'hedges': 5, 'sentences': 168, 'hard': 8}

## Harm check on the v4 map-back bug (the duplicated prime-rate sentence)

v4 applied the fact gate's indices to a differently split script. As a pass in v4.1 it is rejected:

**REJECTED**
- regression: duplicate: The prime rate, in nineteen ninety-three, averaged six percent.
- standing: hedges: 4 (budget 2)
- metrics: {'words': 2075, 'hedges': 4, 'sentences': 168, 'hard': 8}

## The fact patcher on the recorded fact-gate edits

- substituted: "It stopped selling unlimited passes altogether in " -> "It stopped selling unlimited passes in nineteen ni"
- cut: "Borrowed at that rate, the same money costs about fifteen thousand dol"
- substituted: "The prime rate, in nineteen ninety-three, averaged" -> "The prime rate, in nineteen ninety-three, averaged"

Sentences before 169, after 168; duplicates after: none
