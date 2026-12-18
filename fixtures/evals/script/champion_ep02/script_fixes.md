# Proposed script edits for ep02 (from facts_verified.md)

Minimal edits only. `final.txt` was **not** changed. Apply each edit to `final.txt` (spoken, numbers in words) and mirror it in `final_display.txt` (numerals) so the two stay sentence-aligned. Re-run `studio.craft.lint` after applying.

## Must fix: contradicted

### 1. P10: companion pass timing (F17 CONTRADICTED)
Sources: a Doc 95 excerpt ("He spent $150,000 two years later to add a 'companion feature'"), the LA Times via its syndications, and Wikipedia.
- **Now:** "He bought his pass in nineteen eighty-seven, and a companion pass with it."
- **Proposed:** "He bought his pass in nineteen eighty-seven, and added a companion pass two years later."
- **Display:** "He bought his pass in 1987, and added a companion pass two years later."

### 2. P14: price rises are pass + companion prices (F07 basis CONTRADICTED)
Sources: Explore.com and View from the Wing give $600K (1990) and $1.01M (1993) as the price with the companion feature.
- **Now:** "American saw where this was going and raised the price. Six hundred thousand dollars by nineteen ninety. More than a million by ninety-three."
- **Proposed:** "American saw where this was going and raised the price. With a companion pass, six hundred thousand dollars by nineteen ninety. More than a million by ninety-three."
- **Display:** "With a companion pass, $600,000 by 1990. More than a million by '93."
- The on-screen card "$600K (1990) · $1M+ (1993)" should say "pass + companion".

### 3. P24: "That July" reads as 2004
The last year spoken is "April two thousand four" (P21). Vroom's revocation was July 2008.
- **Now:** "That July, airline security handed Jacques Vroom a letter at check-in at Heathrow."
- **Proposed:** "In July two thousand eight, airline security handed Jacques Vroom a letter at check-in at Heathrow."
- **Display:** "In July 2008, …"
- This adds one date opener; notes.md says date openers are at the cap of 3. If lint objects, use "In the summer of two thousand eight, …" or move the year inside the sentence: "Airline security handed Jacques Vroom a letter at check-in at Heathrow in July two thousand eight."

## Should fix: weak or conflicted

### 4. P11: "London for lunch" (F20, attribution conflict)
Travel Radar gives the London/Paris lunch trips to **Vroom**, and The Hustle's passage is ambiguous. The Hustle does say Rothstein went to London "sometimes a dozen times per month".
- **Now:** "He flew to London for lunch."
- **Proposed:** "He flew to London, sometimes a dozen times a month."
- **Alternative, no number:** "He flew to London on a whim."

### 5. P03: the boarding-pass detail (F30, scene conflict)
- The LA Times account: an employee handed him a letter after check-in.
- Rothstein's own account: he got it as he was walking on to the plane.
- No source has an agent refusing to print a boarding pass.
- **Now:** "The agent didn't print a boarding pass. Rothstein got a letter instead."
- **Proposed:** "Before he could fly, an American employee handed him a letter."
- P32's "it ended at a check-in counter, with a letter" could become "it ended at O'Hare, with a letter". P01's "walked up to the American Airlines counter … to check in" is fine as is.

### 6. P10: $233,509.93 (F16 SNIPPET-ONLY)
The only source is Wikipedia, citing the contract; a Doc 95 excerpt says he "paid $250,000". **Keep the line only if someone opens the contract (DocumentCloud) or Doc 95 before lock.** Otherwise:
- **Now:** "The main pass, after a credit for an older one, came to two hundred and thirty-three thousand, five hundred and nine dollars, and ninety-three cents. Somebody at American typed the ninety-three cents."
- **Fallback:** "The main pass, after a credit for an older one, came to a little under two hundred and fifty thousand dollars."
- Dropping the "ninety-three cents" joke loses a beat. Better to verify it than cut it.

### 7. P25: good-faith wording (F34, UNVERIFIABLE-HERE)
No excerpt of Doc 95 shows the good-faith analysis. Texas law generally implies no duty of good faith in ordinary contracts, so "as long as it's used in good faith" may misstate the rule.
- **Now:** "…lets a contract hand one side that kind of power, as long as it's used in good faith. She found American had used it in good faith."
- **Proposed, if Doc 95 can't be read before lock:** "…lets a contract hand one side that kind of power."
- Delete the last sentence. Restore it only if Doc 95 shows the court applied a good-faith limit and found it met.

### 8. P17: "around three hundred and fifty thousand" / "about three times"
- Vroom paid $356,000. Rothstein paid about $383,500 on the Wikipedia figures; the LA Times says each paid "more than $350,000".
- Against "more than $1 million" a year, the ratio is 2.6–2.8×.
- **Now:** "Each man had paid around three hundred and fifty thousand dollars for his two passes, once. By the airline's own estimate, it was now paying each of them back about three times that, every year…"
- **Proposed:** "Each man had paid more than three hundred and fifty thousand dollars for his two passes, once. By the airline's own estimate, it was now paying each of them back nearly three times that, every year…"

## Optional

### 9. P12: Vroom's purchase year
The date is Dec 28, 1989 (Wikipedia) or January 1990 (Texas Monthly). "In nineteen eighty-nine" is probably right. If you want zero exposure, use "At the end of the eighties, …".

### 10. P29: on-screen quote truncation
The spoken "may not rely upon the continued availability of any award" is fine. On screen, show "…any award or award level" or add an ellipsis. The "at any time" claim is now VERIFIED-PRIMARY from the 10-K, so this source line can be used on screen: "American Airlines Group, Form 10-K (FY2025): 'we reserve the right to change the terms of the AAdvantage program at any time and without notice.'"

## No change needed (verified)
- P05: prime averaged almost 19% in 1981 (FRED, 18.87%).
- P15: prime 6% in 1993 (FRED).
- P27: the November 2011 bankruptcy (SEC 8-K).
- P30: $10 billion in 2021 (SEC 8-K).
- P08: Crandall quote (secondary, consistent).
- P11: "kind of took hold of me".
- P19: 3,009 / 2,523.
- P22–P23: paragraph 12 paraphrase and "if American determines".
- P25: Judge Virginia Kendall, June 2011.
- P28: May 1, 1981.
