# Bored-viewer panel

6 personas on anthropic/claude-sonnet-5.5, google/gemini-3.8-flash, openai/gpt-5.4-mini heard the script in ~20 s chunks. Hazard = mean probability of leaving during a chunk (a click-away flag counts at least 0.5); predicted retention is the product of survivals. These are simulated viewers: use the curve's shape, not its level, until it is calibrated against real YouTube Studio retention.

Personas:
0. name: Dana; who: 34, ICU nurse, watches WSJ The Economics Of and Modern MBA on the couch. No finance background. Leaves when numbers stack up or she can't picture what is being described.
1. name: Marcus; who: 27, software engineer, watches at 1.5x speed and has seen Wendover's airline video. Leaves the moment he feels he has heard this before or the narrator states the obvious.
2. name: Priya; who: 45, CFO of a mid-size company, reads 10-Ks for fun. Leaves at any overstated or sloppy claim, and stays for a document she has never seen.
3. name: Tom; who: 61, retired, history-channel regular (Fall of Civilizations, Kings and Generals). Wants people, places and consequences. Bored by a mechanism with no humans in it.
4. name: Jess; who: 19, student, on a phone, TikTok-native. Decides in 10 seconds; needs the promise paid fast and something moving on screen.
5. name: Luis; who: 38, points-and-miles hobbyist with a co-brand card. Knows the product cold. Stays only for new information about his own stake, and calls out errors in the comments.

## Round 0 (kept): predicted end retention 10%, 3 failing chunks, below threshold

| chunk | time | retention | hazard | curiosity | clarity | boredom | click-away |
|---|---|---|---|---|---|---|---|
| C01 | 0:00 | `################### ` 94% | 0.063 | 7.33 | 7.67 | 2.67 | 0 |
| C02 | 0:19 | `#################   ` 87% | 0.072 | 7.5 | 7.67 | 2.5 | 0 |
| C03 | 0:42 | `################    ` 79% | 0.092 | 6.33 | 7.67 | 3.33 | 0 |
| C04 | 0:59 | `##############      ` 71% | 0.1 | 6.0 | 7.33 | 3.83 | 0 |
| C05 | 1:20 | `#############       ` 65% | 0.083 | 6.83 | 7.83 | 3.17 | 0 |
| C06 ! | 1:42 | `###########         ` 56% | 0.148 | 6.17 | 6.5 | 4.33 | 0 |
| C07 | 2:21 | `##########          ` 50% | 0.108 | 6.33 | 7.5 | 3.33 | 0 |
| C08 | 2:51 | `#########           ` 47% | 0.055 | 8.0 | 7.83 | 2.17 | 0 |
| C09 | 3:21 | `#########           ` 44% | 0.058 | 7.17 | 8.17 | 2.67 | 0 |
| C10 ! | 3:41 | `########            ` 38% | 0.143 | 7.17 | 6.5 | 3.67 | 0 |
| C11 ! | 4:22 | `######              ` 31% | 0.185 | 6.5 | 6.83 | 4.17 | 1 |
| C12 | 4:58 | `######              ` 29% | 0.058 | 6.8 | 8.0 | 2.8 | 0 |
| C13 | 5:22 | `#####               ` 27% | 0.062 | 6.6 | 7.8 | 3.0 | 0 |
| C14 | 5:39 | `#####               ` 26% | 0.044 | 8.0 | 8.2 | 2.0 | 0 |
| C15 | 6:00 | `#####               ` 24% | 0.064 | 7.2 | 7.6 | 3.0 | 0 |
| C16 | 6:23 | `#####               ` 23% | 0.072 | 6.4 | 7.6 | 3.4 | 0 |
| C17 | 6:39 | `####                ` 21% | 0.08 | 6.6 | 6.8 | 3.4 | 0 |
| C18 | 6:58 | `####                ` 20% | 0.054 | 7.2 | 8.0 | 2.4 | 0 |
| C19 | 7:15 | `####                ` 18% | 0.064 | 6.6 | 7.6 | 3.0 | 0 |
| C20 | 7:53 | `###                 ` 17% | 0.062 | 6.6 | 7.8 | 3.0 | 0 |
| C21 | 8:15 | `###                 ` 16% | 0.054 | 7.4 | 7.6 | 2.4 | 0 |
| C22 | 8:36 | `###                 ` 15% | 0.084 | 6.0 | 7.4 | 3.6 | 0 |
| C23 | 8:53 | `###                 ` 14% | 0.068 | 6.8 | 7.4 | 3.2 | 0 |
| C24 | 9:24 | `###                 ` 13% | 0.072 | 6.4 | 7.6 | 3.4 | 0 |
| C25 | 9:41 | `##                  ` 12% | 0.056 | 7.2 | 7.4 | 2.6 | 0 |
| C26 | 10:06 | `##                  ` 12% | 0.054 | 6.8 | 7.6 | 2.4 | 0 |
| C27 | 10:31 | `##                  ` 11% | 0.044 | 7.2 | 8.4 | 1.8 | 0 |
| C28 | 10:50 | `##                  ` 10% | 0.06 | 6.0 | 8.4 | 2.6 | 0 |
| C29 | 11:18 | `##                  ` 10% | 0.028 | 5.0 | 9.0 | 2.0 | 0 |

Editor's rubric (openai/gpt-5.4): weighted 8.66, PASS; weakest people_stakes; exits per 3 min per persona 0.04. click_paid 10, curiosity 8, people_stakes 7, turns 9, clarity 8, specificity 10, voice_humour 8, originality 9, payoff 9, visual_writeability 10

What they'd tell a friend:
- name: Dana; who: 34, ICU nurse, watches ...: When United borrowed billions against its miles program, the banks got locked-down protections, while the program kept the freedom to change what my miles are worth, and that freedom is still there after the loan was repaid. (best: The reveal that the program earned more while planes were grounded, because people kept swiping cards and nobody redeemed.; worst: The waterfall and the pile of contract terms, where I had to hold a list of payment order in my head.; recommend: True)
- name: Marcus; who: 27, software engineer...: When airlines pledged their loyalty programs for bailout billions in 2020, Wall Street secured daily cash sweeps and strict covenants, while pitching the airlines' total freedom to devalue customer miles as their primary credit protection. (best: The breakdown of the pitch deck quotes showing that the 'ability to nimbly control redemption costs' (devaluing points) was literally marketed to lenders as a debt-service guarantee.; worst: C19-C20, where the script pauses to give the well-worn airline PR defense about dynamic pricing balancing supply and demand.; recommend: True)
- name: Priya; who: 45, CFO of a mid-size ...: Airlines used the loyalty program’s cash flows and pricing discretion as collateral protection for lenders, while members’ miles sat as the more flexible, less protected claim. (best: The explanation that the program could dynamically reprice awards while the lenders got a daily sweep and first claim.; worst: A few lines leaned a little too hard on clever phrasing like the cage/napkin motif, though it never got sloppy.; recommend: True)
- name: Tom; who: 61, retired, history-cha...: When United borrowed billions in 2020 the banks got a locked, first-in-line claim on the miles program's cash, while members' miles stayed a claim the program could reprice at will, and the loan is now repaid but that freedom remains. (best: The paradox that United's grounded airline had a good spring because its miles currency kept earning while nobody redeemed.; worst: The run of lender-deck quotes and the waterfall in the middle, a stretch of clauses and levers with no people.; recommend: True)
- name: Jess; who: 19, student, on a phone...: Airlines used their frequent flyer programs as collateral for huge bank bailouts in 2020 because grocery credit card swipes kept making money even when planes weren't flying. (best: Finding out that frequent flyer programs actually made 80% more cash when all the planes were grounded in 2020.; worst: The endless breakdown of Cayman Island SPVs and Wilmington Trust accounts in C10-C11.; recommend: False)
- name: Luis; who: 38, points-and-miles ho...: United’s lenders got daily control over MileagePlus cash flow, but members were left holding a much looser claim whose value United could reprice at will. (best: The line that the banks got a cage, while members got full discretion on the napkin.; worst: A couple of the financing/structure lines felt a bit jargon-heavy, especially the Cayman SPV section.; recommend: True)

- **C06** (1:42) NUMBER_FOG: Rollforward, percentages and 700 million; a dense stretch with no humans. | Throwing out rollforward stats, breakages, and seven hundred million without showing me anything punchy.
- **C10** (3:41) CONFUSED: Jargon dump about Cayman Islands trademarks and shell company licensing is super dense to listen to on a phone.
- **C11** (4:22) SLOW: Valve, tripwire, covenants; list of clauses with no characters. | Listing every clause of a corporate loan agreement feels like reading a textbook aloud. Zero visual energy, way too bogged down in financial fine print.

## Round 1: predicted end retention 12%, 3 failing chunks, below threshold

| chunk | time | retention | hazard | curiosity | clarity | boredom | click-away |
|---|---|---|---|---|---|---|---|
| C01 | 0:00 | `################### ` 95% | 0.047 | 7.33 | 7.83 | 2.5 | 0 |
| C02 | 0:19 | `##################  ` 92% | 0.04 | 8.0 | 8.17 | 2.0 | 0 |
| C03 | 0:42 | `#################   ` 86% | 0.062 | 6.67 | 8.0 | 3.0 | 0 |
| C04 | 0:59 | `################    ` 80% | 0.072 | 6.33 | 7.67 | 3.5 | 0 |
| C05 | 1:20 | `###############     ` 75% | 0.062 | 6.83 | 8.0 | 3.0 | 0 |
| C06 | 1:42 | `##############      ` 70% | 0.063 | 7.33 | 7.33 | 3.0 | 0 |
| C07 | 2:21 | `#############       ` 66% | 0.058 | 7.17 | 7.83 | 2.83 | 0 |
| C08 | 2:51 | `#############       ` 64% | 0.037 | 8.17 | 7.83 | 2.0 | 0 |
| C09 | 3:21 | `############        ` 61% | 0.045 | 7.0 | 8.67 | 2.67 | 0 |
| C10 | 3:41 | `###########         ` 56% | 0.077 | 7.83 | 7.17 | 3.0 | 0 |
| C11 | 4:23 | `##########          ` 52% | 0.078 | 7.0 | 7.83 | 2.83 | 0 |
| C12 | 4:44 | `#########           ` 46% | 0.102 | 6.67 | 7.83 | 3.17 | 0 |
| C13 | 5:00 | `########            ` 42% | 0.088 | 6.83 | 8.17 | 3.33 | 0 |
| C14 | 5:24 | `########            ` 39% | 0.078 | 6.5 | 8.0 | 3.17 | 0 |
| C15 | 5:40 | `#######             ` 37% | 0.055 | 8.17 | 7.83 | 2.33 | 0 |
| C16 | 6:02 | `#######             ` 34% | 0.068 | 7.33 | 7.33 | 2.83 | 0 |
| C17 | 6:25 | `######              ` 31% | 0.087 | 6.5 | 7.5 | 3.33 | 0 |
| C18 ! | 6:41 | `#####               ` 27% | 0.132 | 6.67 | 7.0 | 3.67 | 0 |
| C19 | 7:00 | `#####               ` 25% | 0.08 | 7.17 | 8.5 | 2.83 | 0 |
| C20 ! | 7:17 | `####                ` 22% | 0.143 | 6.33 | 7.67 | 3.83 | 0 |
| C21 ! | 7:55 | `####                ` 18% | 0.157 | 6.17 | 7.67 | 3.83 | 1 |
| C22 | 8:17 | `###                 ` 17% | 0.05 | 7.4 | 7.8 | 2.6 | 0 |
| C23 | 8:38 | `###                 ` 16% | 0.062 | 6.4 | 7.6 | 3.2 | 0 |
| C24 | 8:55 | `###                 ` 15% | 0.05 | 7.4 | 7.6 | 3.0 | 0 |
| C25 | 9:26 | `###                 ` 14% | 0.06 | 6.6 | 8.2 | 3.2 | 0 |
| C26 | 9:43 | `###                 ` 14% | 0.048 | 7.0 | 7.8 | 2.6 | 0 |
| C27 | 10:08 | `###                 ` 13% | 0.052 | 6.8 | 8.0 | 2.4 | 0 |
| C28 | 10:33 | `###                 ` 13% | 0.032 | 7.8 | 8.6 | 1.8 | 0 |
| C29 | 10:52 | `##                  ` 12% | 0.044 | 6.8 | 8.6 | 2.4 | 0 |
| C30 | 11:20 | `##                  ` 12% | 0.026 | 5.6 | 9.0 | 2.0 | 0 |

Editor's rubric (openai/gpt-5.4): weighted 8.1, PASS; weakest people_stakes; exits per 3 min per persona 0.04. click_paid 9, curiosity 8, people_stakes 6, turns 8, clarity 8, specificity 9, voice_humour 8, originality 9, payoff 8, visual_writeability 9

What they'd tell a friend:
- name: Dana; who: 34, ICU nurse, watches ...: United borrowed billions from banks against its miles program, and the banks got airtight protections while the loan paperwork described the airline as free to change what my miles are worth. (best: The reveal that the airline was grounded but its miles program had a decent quarter because people kept swiping cards and stopped flying.; worst: The stretch around the waterfall and the nimbly quote, which repeated the lender-protection point.; recommend: True)
- name: Marcus; who: 27, software engineer...: Airlines used their loyalty programs as bankruptcy-remote collateral for billions in pandemic debt by proving to Wall Street they had total contractual freedom to devalue customer miles at will. (best: The breakdown in C10-C11 of the Cayman Islands bankruptcy-remote entity renting its own brand back for 100% of revenue with a daily cash sweep.; worst: C24-C25 listing Delta and American doing the exact same thing felt slightly like filler context.; recommend: True)
- name: Priya; who: 45, CFO of a mid-size ...: Airlines used frequent-flyer programs as lender collateral by giving banks hard protections while keeping the power to reprice miles, and the member liability kept growing even after the loans were repaid. (best: The reveal that the lenders got a daily cash sweep and the members just got ‘full discretion.’; worst: The ‘beautiful loan’ / ‘nimbly’ style drifts a little too close to editorial flourish.; recommend: True)
- name: Tom; who: 61, retired, history-cha...: United, Delta and American borrowed billions against their loyalty programs with lenders getting strict protections, while members' miles stayed subject to the airline's discretion over pricing, and the lenders are now repaid but the discretion remains. (best: The grounded airline whose mileage program had a good spring, and the program renting its own name for everything it earned.; worst: The stretch of lender-deck quotes and waterfall mechanics in the middle, with no people in it.; recommend: True)
- name: Jess; who: 19, student, on a phone...: Airlines used their frequent flyer programs as collateral to borrow billions from banks during COVID, promising banks strict payments while keeping the right to devalue flyer miles whenever they want. (best: Realizing the airline's miles program actually made more cash during peak COVID because people were swiping for groceries while nobody flew.; worst: The middle stretch from C10 to C13 detailing Cayman Island shell companies and trust accounts that felt like a corporate law lecture.; recommend: False)
- name: Luis; who: 38, points-and-miles ho...: United used the loyalty program as lender collateral, while members’ miles stayed an unsecured, repriced claim on the balance sheet. (best: The explanation that the banks got a daily cash sweep while members were left with ‘full discretion’ on the value of their miles.; worst: The late recap around C29 felt like restating the thesis after it was already clear.; recommend: True)

- **C18** (6:41) NO_QUESTION,NUMBER_FOG: Mechanism with no humans, but the fifth-place line is coming. | A bit too much corporate finance mechanics for a phone watch.
- **C20** (7:17) SLOW: Narrator is pausing to do a 'to be fair' lecture that slows the vibe.
- **C21** (7:55) SLOW: Rehashing the exact same business model explanation from three different perspectives; lost my patience on mobile.
