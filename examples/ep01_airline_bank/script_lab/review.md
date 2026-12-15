# Adversarial review: drafts A, B, C, then the final

Two reviewers, both harsh:
- **(R) Retention editor**: "where do I click away?"
- **(F) Fact-checker**: "show me the line in the filing."

The scores are judgement, not measurement. Calibrate them against real audience-retention curves once episodes are live.

## Measured liveliness

Computed with the same sentence splitter as `make.py`.

| Script | Sentences | Words | ~Runtime @160 | Mean words | Spread (stdev) | "Then…" openers | But/So/Because openers | Questions |
|---|---|---|---|---|---|---|---|---|
| current `script.txt` | 45 | 413 | 2:35 | 9.2 | 5.8 | 3 | 2 | 1 |
| draft A | 59 | 640 | 4:00 | 10.8 | 7.2 | 0 | 2 | 1 |
| draft B | 57 | 604 | 3:47 | 10.6 | 6.1 | 1 | 4 | 3 |
| draft C | 55 | 595 | 3:43 | 10.8 | 6.3 | 0 | 5 | 1 |
| **final** | 60 | 620 | 3:53 | 10.3 | 6.9 | 1 ("Then the rivals followed", a causal "then") | 3 | 3, none adjacent |

None of them contains anything from `banned_phrases` or `lab.AI_TELLS`, and none uses "actually".

---

## Draft A: "The Document"

### (R) Retention

- **Hook.** Strong: two exact numbers by 0:25 and "Not a plane. Not a route." at 0:34. But the first 5 s ("filed a short document with federal regulators") is the dullest sentence in the draft, at the most expensive moment. Frame 0 must be motion, not a sentence about paperwork.
- **0:54–1:36 is a number avalanche:** $10,000, 15,000, 2¢, $300, 1¢, $150, 50%, $5.3B, 70%, one in seven. That is ten figures in 42 s. The swipe example is vivid, but it needs half as many numbers.
- **"A central bank, with a drinks cart."** The best joke in all three drafts. Keep it.
- **Missing: a reason to care who is lending.** "Every reason to say no" opens the loop, then the draft forgets the lender until 2:30.
- **Ending.** Strong: "The bank, though, never closed" is a true final turn and pays off the title.
- **Length.** 640 words is at the ceiling. With pauses it runs past 4:00.
- **Score: 7/10.**

### (F) Facts

- **"On June fifteenth … filed".** OK (8-K filed 2020-06-15).
- **"what it earned in 2019 × 12".** This is EBITDA, not net income. "Earned" is an acceptable plain-English gloss, but the screen must show "12 × 2019 EBITDA".
- **"Partners bought half as many miles".** ✗ The slide shows *cash collections* down about 50%, not miles. → "Cash from selling miles fell by half". Fixed in the final.
- **"almost nobody was redeeming".** ~ Redemptions fell about 83%, not to zero. → "redemptions collapsed". Fixed in the final.
- **"sold it to banks".** ~ About 71% of cash came from third parties, mostly Chase, but also hotels, car rental and retail. → "sold it to partners like Chase". Fixed in the final.
- **"For most of a century, United sold the trip".** OK.
- **Kirby quote.** See flag K below.

## Draft B: "The Lender's Seat"

### (R) Retention

- **Hook.** It opens on a name the audience doesn't know (Kirby), and the thumbnail's promise ($22B vs $11.5B) does not arrive until 0:41–0:51. A viewer who clicked for the two numbers waits 40 s. That is a fail on the click-confirmation rule.
- **"It was a terrible week to get the job."** Filler and editorial.
- **The middle is the best of the three.** "You are the lender. Why would you take that bet?" turns exposition into an argument with numbered answers. Each answer is a built-in re-hook, and the objection ("lenders assume the worst … What stops United…?") is a genuine but/therefore turn. **Steal it.**
- **"A five billion dollar commitment became six point eight billion"** gives the climax motion, which "In return, $6.8B" lacks.
- **"Easy to read this as a desperate airline… The filings tell a quieter story."** Nice, voice-true, but it costs 8 s.
- **Ending.** The Kirby bookend is weaker than the "trip / promise" line because Kirby has no arc. We know nothing about him beyond his title and one quote.
- **Score: 6.5/10.**

### (F) Facts

- **Kirby CEO "on May twentieth".** OK. The 8-K of 2020-05-12 says he becomes CEO "immediately following" the May 20, 2020 annual meeting, and the 8-K of 2020-05-22 refers to his "transition to the role of CEO".
- **"Twenty-three days into his tenure".** OK: May 20 → June 12 (the commitment-letter date in the June 15 8-K) is 23 days.
- **Goldman Sachs, Barclays, Morgan Stanley.** OK (June 15 8-K: "Goldman Sachs Lending Partners LLC … Barclays Bank PLC and Morgan Stanley…").
- **"That quarter, revenue would fall eighty-seven percent".** OK (Q2: −87.1%).
- **"$2 billion of liquidity".** OK.
- **"The term loan in 2024".** OK (prepaid July 2024).
- **"A debt, payable in seats instead of cash".** ~ Miles can also be redeemed for non-air awards. → "can repay in seats". Fixed in the final.

## Draft C: "Follow the Swipe"

### (R) Retention

- **Hook.** The most personal ("If you bought groceries with a United credit card…"), and "Your name was in the deal too" is the strongest stakes line in the whole lab. **Steal it.**
- **But the hook is abstract plumbing:** an account, swept into another account, pledged to lenders. It runs for 25 s before the viewer knows why it matters.
- **It also fails the click-confirmation rule.** The thumbnail paradox arrives at 1:30.
- **"It was a mint" / "the mint was still printing".** A clean, sustained metaphor. But "mint" competes with the title's "bank", and the episode is sold as "bank".
- **"Back to the groceries"** is a satisfying callback.
- **Ending.** "they found out what they were really selling. The promise of one" generalises to all airlines and is softer than the current line.
- **Score: 6/10.**

### (F) Facts

- **"Late 2020" sweep.** OK. The financing closed July 2, 2020, and the sweep is in the term sheet.
- **"an account under the control of a lenders' agent".** OK ("subject to control of the Master Collateral Agent").
- **"They got paid first. The program got what was left."** OK, per the waterfall. Note that the presentation's waterfall also includes reserves and a conditional 50% excess cash-flow sweep, so "what was left" is a simplification.
- **"one of the strangest loans in airline history".** Opinion, framed as opinion. OK.
- **"Wall Street lenders".** ~ The notes were sold to institutional investors and the loan was syndicated. "Lenders" is fine. "Wall Street" is colour, not a claim about each holder.
- **"a parked plane earns nothing".** OK as a general truth, but it implies the planes were unavailable as collateral. United also borrowed against aircraft in 2020, so don't build an argument on it. It was not used in the final.

---

## Verdict

**Draft A wins as the spine.** It is the only draft that:
1. confirms the thumbnail inside 20 s;
2. keeps the strongest existing beats ("Not a plane…", "It went up", the 2008 proof);
3. pays off the title at the end ("The bank, though, never closed").

The final then grafts on three things:
- **From B:** the lender's-seat middle (question → three answers → objection → "So United built a cage" → "the banks said yes, and then some"). This fixes A's number avalanche by giving every figure a job in an argument.
- **From C:** the "your name … collateral" stakes line, moved up to 0:47 so the personal stake arrives inside the first minute.
- **Retention edits on top:**
  - The swipe example is cut from 7 figures to 3 (2¢ / 1¢ / 50%).
  - "Not a route" becomes "Not a ticket", which plants the closing line "United sold tickets."
  - "And United wasn't bragging. It was asking." puts the stakes at 0:34 instead of 1:14.

### (R) Harsh pass on the final

| t | Note | Action |
|---|---|---|
| 0:00 | "did some math in public" is better than "filed a document", but frame 0 still needs motion | Visual: jet pushback, hard cut to the 8-K line (beat sheet) |
| 0:12 | "Days before, the stock market valued…": still 17 words before the number lands | Accepted. The number lands on the stressed final word. Keep the 0.4 s pause before "about eleven and a half". |
| 0:36 | Sentence 14 is long (26 words) with three clauses | Accepted for rhythm. It is followed by sentences of 3–6 words. Read it with a comma-pause. |
| 1:11–1:37 | Still 5 figures in 26 s (2¢, 1¢, 50%, $5.3B, 70%), plus "one in seven" | Each gets its own card. "One in seven" is said as words, not a figure. Watch-test it. If it drags, cut "more than seventy percent of it from partners". |
| 2:00 | The "honest footnote" risks deflating the best reversal | Keep it. It is the critic's top accuracy fix, and the voice profile's "honest aside" says it buys trust. Deliver it lightly. |
| 3:03 | The Kirby quote is the only human voice. A licensed real photo is mandatory, or the beat dies. | Beat sheet |
| 3:47 | "When the trips stopped" overstates: capacity was down 87.8%, not 100% | Accepted as idiom. The critic passed the identical clause in v4. |

**Retention score, final: 8/10** on the page. What would move it to 9 is not words: frame-0 motion, numbers on the beat, and real photos where the beat sheet marks them.

---

## (F) Fact-check of `final.txt`: every claim to its source

Source keys are listed in `beat_sheets.md`. FB = `docs/research/episodes/airline_bank_factbase.md` section.

| # | Claim (spoken) | Status | Source |
|---|---|---|---|
| 1–4 | June 2020, United's math: one part × 12 × 2019 earnings ≈ $22B | VERIFIED | 8-K 2020-06-15, Item 8.01: "Multiplying MPH 2019 EBITDA by a factor of 12 equates to a MileagePlus valuation of approximately $21.9 billion" (FB 1.1). "Earned" glosses EBITDA, so show "EBITDA" on screen. |
| 5 | "Days before", stock market value of all shares ≈ $11.5B | DERIVED | $39.66 close on June 12, 2020 (424B5 of 2020-06-15) × 290.4M shares (Q1 10-Q cover). June 12 is 3 days before the June 15 filing (FB 2). |
| 6 | "priced by United at nearly twice the whole company's stock" | DERIVED | 21.9 / 11.5 = 1.9. "Priced by United" follows the critic's v4 note 3, and the wording follows FB "Do not say" (stock market value, not enterprise value). |
| 9–10 | Frequent flyer program, from 1981 | VERIFIED | Presentation: MileagePlus "established in 1981" (FB 6) |
| 14 | Planes parked; about $40M of cash a day | VERIFIED | Q2 2020 release: "averaged $40 million a day". 10-Q: "temporarily grounded". "Burning through cash" wording per FB 5. |
| 14 | Needed to borrow billions against the program | VERIFIED | June 15 8-K, $5.0B commitment |
| 15 | Name, member number, earn and spend history were collateral | VERIFIED | Presentation IP list: "member name and contact information, MileagePlus numbers … accrual and redemption history". Contributed to MIPA and secured on a first-priority basis (FB 1.3). Read directly for this lab. |
| 20 | United card → Chase buys the miles with real money | VERIFIED | FY2019 10-K, Chase co-brand agreement. Presentation: partners buy miles, with a "Monthly purchase of miles". |
| 21–23 | Illustrative: partner pays 2¢ a mile; program pays airline 1¢ a mile; "a 50% profit" | VERIFIED (illustrative, said as such) | Presentation: "Partner buys 15K miles at $0.02 per mile" … "MPH buys seat from United for $0.01 per mile or $150 for a 50% profit". Read directly. |
| 24 | 2019 mileage sales about $5.3B, more than 70% from partners | VERIFIED | Presentation: $5,330M total, $3,803M third party = 71% (FB 4) |
| 25 | About one mile in seven never spent | VERIFIED | FY2019 10-K: 14% "not expected to be redeemed" (FB 7) |
| 28 | "full discretion" to change what the rewards were worth | VERIFIED | Presentation: "MPH has full discretion to use various levers to change both the awards offered to program members and the value of these awards". Read directly. |
| 31 | April–May 2020 miles earned on United down about 97% | VERIFIED | Presentation COVID slide (FB 4) |
| 32–34 | Program cash flow went up about 80% | VERIFIED | Net cash flow ~$330M → ~$590M, "~80%" (presentation; read directly) |
| 35 | Cash from selling miles fell by half; redemptions collapsed | VERIFIED | "Cash collections ~$870 ~$455 ~(50%)"; "~83% decline in miles redeemed" |
| 36 | Part of the money was United refunding the program for cancelled awards | VERIFIED | "~126% increase in miles returned due to cancellations, resulting in cash flowing back to MPH from United". Closes critic v4 issue 1. |
| 38–39 | 2008 recession: United revenue −19%, program −2% | VERIFIED | Presentation: "United revenue declined 19% while MPH revenue only declined 2%" |
| 44 | Brand and member-data rights into a new Cayman company, bankruptcy-remote | VERIFIED | "newly-formed bankruptcy-remote-structured Cayman SPV to hold all IP collateral". The wording "rights … went into" avoids the relocation implication (critic note 4). |
| 45 | All program revenue swept daily; lenders paid first | VERIFIED | Term sheet: "All revenues of MPH … swept daily into a segregated collection account … pledged to secure the Loans on a first-priority basis" |
| 46 | Shutting the program down = default | VERIFIED | Term sheet events of default: "Exit, termination or cancellation of the MileagePlus program" |
| 49 | $5B commitment grew to $6.8B | VERIFIED | 8-Ks of 2020-06-15 and 2020-06-26 (FB 1.2) |
| 50 | Kirby, new CEO, July: "the largest debt financing deal in aviation history" | **VERIFIED quote, flag K** | Q2 release of 2020-07-21, Kirby quote (read directly). CEO since May 20, 2020 (8-Ks of 2020-05-12 and 2020-05-22). See flag K. |
| 52 | Delta $9B against SkyMiles; Amex cash down less than 5% in H1 2020 | VERIFIED | Delta Ex. 99.1 of 2020-09-17. Delta 8-K of 2020-09-14: "cash received from sales to American Express declined by less than 5% … to $1.9 billion" (FB 3.1, 3.2). |
| 53 | American $10B | VERIFIED | AA press release of 2021-03-10, closed 2021-03-24 (FB 3.3) |
| 54 | About nine months, about $26B | DERIVED | June 12, 2020 → March 2021. 6.8 + 9.0 + 10.0 = 25.8 (FB 3.4). |
| 55 | Paid back by July 2025 | VERIFIED | FY2025 10-K: "all indebtedness secured by the MileagePlus assets have been fully repaid". Notes redeemed July 7, 2025 (FB 1.5). |
| 57 | End of 2025, about $7.8B of miles owed | VERIFIED | FY2025 10-K frequent flyer deferred revenue $7,777M (FB 7) |
| 58 | Can repay in seats, at prices it sets | VERIFIED | Presentation: award pricing via a "dynamic pricing engine for Air Awards, set at MPH's discretion" |
| 59 | "most of its ninety-four years" | VERIFIED | Q2 2020 release: "94-year history". "Most of" covers the 1926 airmail-only start. |
| 60 | "borrowed against the promise of one" | OK | Follows critic v4 note 2's softened wording. It does not claim the loan alone kept United flying. |

### Flag K: the Kirby quote

**What is solid**
- The quote is verbatim from United's Q2 2020 release.
- That release lists "completing the largest debt financing deal in aviation history" among the quarter's actions.
- The release's financial-actions section leads with "raised $6.8 billion in financings secured against MileagePlus".

**What is inferred**
- The quoted sentence does not itself name the deal. The script does not name it in the quote either: "told investors the airline had completed …". But the placement implies the MileagePlus deal.
- No other single financing in that release is comparable in size.
- A search result says IFR called the MileagePlus deal the largest-ever airline capital-markets offering. That is secondary, and the page could not be fetched from this session.

**Recommendation**
- Keep the line.
- On screen, show the release with the quote and the $6.8B MileagePlus bullet in the same frame.
- If the lead wants zero inference, replace it with: "That July, United's new chief executive, Scott Kirby, called the quarter the most difficult in the airline's ninety-four-year history." That is verified from the same release, but sentence 59 would then need "ninety-four" changed to avoid repeating it.

### Do-not-say list: all clear

- No "appraisers".
- No "$10B market value".
- No Delta or AA valuations.
- No Chase-specific dollar figure.
- No "worth more than the airline" without "stock".
- No "$5B borrowed" (the $5B is said as the commitment that grew).
- No flat "first ever" claim.
- No "first frequent-flyer program ever".
- No "$40M losses".

### Captions

`final_display.txt` and `final.txt` both split into **60 sentences** under `make.py`'s splitter (`(?<=[.?!])\s+`). Every sentence corresponds one to one, with the same words; only the numerals and the quote marks differ.
