# EP01 script lab: craft notes

**Goal.** Make "The Airline That Became a Bank" gripping without giving up one point of accuracy.

**Files**

| File | What it is |
|---|---|
| `draft_a.txt`, `draft_b.txt`, `draft_c.txt` | Three structural bets |
| `beat_sheets.md` | Beats and real-material visuals for every draft and for the final |
| `review.md` | Adversarial retention edit and the fact-check |
| `final.txt` | Spoken text |
| `final_display.txt` | Same 60 sentences, with numerals, for captions |

---

## 1. Principles applied, with sources

### 1. Link beats with "but" and "therefore", never "and then"

Trey Parker and Matt Stone's rule: if story beats are joined by "and then", it is a list, not a story. Each beat should be caused by the previous one ("therefore") or complicate it ("but").

Sources:
- Coverage of their NYU appearance: [Cracked](https://cracked.com/article_43358_trey-parker-and-matt-stones-surprise-nyu-class-contains-some-great-writing-advice.html), [The Hustle](https://thehustle.co/the-storytelling-secrets-that-netted-matt-stone-and-trey-parker-600-million-dollars)
- Tony Zhou's video essay on the same idea: [No Film School](https://nofilmschool.com/2015/04/tony-zhou-storytelling-video-essay-f-fake-therefore-but-and-then)
- Accounts differ on the date of the talk (2011 or 2014). The rule itself is consistent across them.

How we apply it:
- The current script is built on "Then": "Then, in 1981…", "Then the banks showed up", "Then came the spring of 2020". That is chronology.
- The final is built on a question and its answers: "Why would you take that bet?" leads to "The first answer…", "The second answer sounds wrong…", "The third…", then "But lenders assume the worst…", then "So United built a cage".

### 2. A curiosity gap needs partial knowledge

Loewenstein's information-gap theory: curiosity is the feeling of deprivation from a specific gap between what we know and what we want to know. It needs some knowledge first. We are not curious about what we know nothing about.

Source: Loewenstein, G. (1994), "The Psychology of Curiosity: A Review and Reinterpretation", *Psychological Bulletin* 116(1), 75–98. [Golman & Loewenstein summary (CMU)](https://www.cmu.edu/dietrich/sds/docs/golman/golman_loewenstein_curiosity.pdf).

How we apply it: the hook gives two exact numbers (known) and withholds *why* they coexist (gap). Two gaps then run in order:
- How can a coupon be worth that much? Answered by 2:20.
- Why would a lender believe it? Answered by 2:56.

### 3. Confirm the click in the first seconds, then open a bigger question

The leaked MrBeast production guide (authenticity is disputed but widely reported) treats the first minute as the point where viewers judge whether the thumbnail's promise is met.

Sources: [Simon Willison's notes](https://simonwillison.net/2024/Sep/15/how-to-succeed-in-mrbeast-production/), [Tubefilter](https://www.tubefilter.com/2024/09/17/mrbeast-internal-production-guide-leaked-key-points/). The repo's own `fixtures/quality_bar.json` (criterion `hook`) states the same rule.

How we apply it:
- The thumbnail is "ITS FREQUENT FLYER PROGRAM $22B / THE WHOLE AIRLINE'S STOCK $11.5B".
- The final says both numbers by 0:19.
- It then raises a bigger question at 0:34: "And United wasn't bragging. It was asking."
- Draft C puts the paradox at 1:30, so it fails this test. That is the main reason it lost.

### 4. Re-hook every 30–45 seconds

A re-hook is a new question, reversal or raise in stakes at each section boundary. The TubeLab `script-breakdown` skill tags these beats as `re-hook` and `mini-payoff`, and notes that "late re-hooks are what hold a long video". General guides put a pattern interrupt every 60–90 s. Those timings come from single creators, not studies, so we use the tighter interval because the video is short.

How we apply it: the final's longest stretch without a turn is 37 s (1:01–1:38). The turns land at:
- 0:24 Not a plane
- 0:34 It was asking
- 0:47 your data
- 0:56 the lender question
- 1:38 currency
- 1:51 sounds wrong
- 2:00 it went up
- 2:22 objection
- 2:29 cage
- 2:56 yes
- 3:11 rivals
- 3:32 the bank never closed
- 3:47 bookend

### 5. Close loops in the order they were opened

This is the repo's own rule, in `studio/schemas/creative.py`: `arc_problems` flags loops that close out of order. Several creator guides also cap the number of simultaneously open loops at about two.

How we apply it: the final opens only two loops: the paradox (why is it worth this) and the lender question. It closes them in that order.

### 6. Stakes need a person, ideally the viewer

The repo's audience panel persona "curious 40-year-old … stays for people and stakes" is ignored by the current script, which has no person in it.

How we apply it:
- The verified IP list (member name, MileagePlus number, accrual and redemption history) lets us say, truthfully, that the viewer's own account was part of the collateral.
- Scott Kirby (CEO from May 20, 2020, per the 8-K of 2020-05-12) gives the deal a face and a quote.
- "You're the lender" turns 60 s of numbers into a decision the viewer is making.

### 7. Specific beats abstract

The channel voice profile calls for "the specific object" and "the receipt: quote one dry line from a filing, then translate it". The filings supply better receipts than the current script uses:
- "a 50% profit" (United's own slide)
- "full discretion … to change … the value of these awards"
- "the most difficult financial quarter in its 94-year history"
- "the largest debt financing deal in aviation history"

### 8. Write for the ear

- Numbers are spelled as spoken, one big number per sentence where possible.
- Long sentences are followed by short ones.
- No rhetorical questions back to back. The final has three questions (0:59, 1:59, 2:24), and none is adjacent to another.
- No banned phrases. We checked against `fixtures/channel_business.json` `banned_phrases` and `lab.AI_TELLS`: no hits.

### 9. Earn the title

The title promises "became a bank". The current script pays it with one simile at 1:09 and never again. The final pays it three times:
- printing a currency it can devalue: "full discretion"
- a central-bank joke
- the closing "the bank, though, never closed", with $7.8B of miles still owed. That is a liability, in plain English a debt.

### 10. Honesty buys trust

This is the voice profile's "honest aside", and Johnny Harris and Wendover-style explainers use the same move: show the document and concede the caveat on screen. We could not find a verifiable public account of their writing process, so we cite only what we could read.

How we apply it: the final says "honest footnote, part of the money was United itself", which fixes the critic's top accuracy risk. It also admits that United had a motive to make $22B big (implicit in "wasn't bragging, it was asking").

---

## 2. Diagnosis of the current script (`script.txt`, 413 words, about 2:30 at 165 wpm)

Times are computed from word counts at 165 wpm. Attention is our judgement, 1–10.

| # | t | Line | Att. | Why |
|---|---|---|---|---|
| 1 | 0:00 | "In June 2020, United Airlines put a price on one piece of itself, using its own math." | 7 | Good tease. "using its own math" is accurate but abstract. Say the math (×12). |
| 2 | 0:06 | "About twenty-two billion dollars." | 8 | Lands. |
| 3 | 0:08 | "As United made that number public, the stock market valued all of United's shares…" | 6 | A 21-word sentence with a subordinate opener delays the second number. Slightly loose on timing: the price is from June 12, the filing from June 15. |
| 4 | 0:15 | "One piece, worth nearly twice…" | 7 | "worth" overstates a self-valuation (critic note 3). |
| 5–7 | 0:19 | "Not a plane. Not a route. It was a frequent flyer program." | 8 | The best beat. Keep it. |
| 8–9 | 0:23 | "Since its first mail flight in 1926 … The trip." | **3** | **The first big drop.** Straight after the payoff, the video goes back 94 years. No question is open, so the viewer has no reason to wait. This is the "and then" history lesson. |
| 10–13 | 0:29 | 1981, "United followed within days", "A coupon." | 4 | Chronology continues. The 1981 detail is useful but costs 10 s with no stakes. |
| 14 | 0:39 | "Then the banks showed up." | 6 | A decent turn, but "Then" again. |
| 15–16 | 0:41 | Chase buys miles; 2¢ / 1¢ | 6 | Good mechanism. The 2¢/1¢ point lacks its punchline: United's slide literally says "a 50% profit". |
| 17–19 | 0:56 | $5.3B, 70%, one in seven | **4** | **The second drop.** Three numbers in 13 s, with no "so what". |
| 20 | 1:09 | "printing its own currency, like a central bank" | 7 | The title's thesis, said once in a simile and never paid off. |
| 21–23 | 1:14 | Spring 2020, parked, $40M/day | 7 | Stakes finally arrive, 74 s in. They belong in the first 40 s. |
| 24–26 | 1:22 | −97%, "And the program's cash flow? It went up." | 9 | The best reversal in the film. Keep it. |
| 27–28 | 1:30 | "Cash from selling miles fell by half. But almost no one…" | 6 | Correct, but it reads as a qualifier. It needs the "honest footnote" framing to turn the caveat into trust. |
| 29 | 1:38 | "That was the pitch." | **3** | A pitch to whom? The lender has never been introduced, so this line refers to nothing. **The third drop**, at the moment the story should accelerate. |
| 30–31 | 1:40 | 2008 −19% vs −2% | 7 | A perfect proof, but it floats. Framing it as "the third answer" makes it land. |
| 32–34 | 1:45 | "So United offered lenders something strange. Not the planes. The miles." | 6 | It echoes "Not a plane" but repeats the same structure. |
| 35 | 1:49 | Cayman, "pledged it" | 5 | "It moved" implies relocation (critic note 4). It is also dense legal content without the viewer's stake. Add "your name … was collateral". |
| 36–38 | 1:56 | Sweep, default, "could not walk away from its coupon" | 7 | A good button. |
| 39–42 | 2:10 | $6.8B, Delta, American, $26B | 5 | A list of numbers with no human beat and no quote. "In return" is flat for the climax. |
| 43 | 2:20 | "United paid its loan back by July 2025." | 5 | Resolution without a final turn. "Became a bank" is never closed. |
| 44–45 | 2:23 | "sold the trip … promise of one" | 7 | Good bookend. The "almost a century" plant was 2 minutes earlier, and only in a history aside. |

**Pattern**
- Strong at 0:00–0:23 and 1:22–1:30.
- Three troughs: 0:23–0:39 (history), 0:56–1:09 (number dump), 1:38 (a pitch with no listener).
- The story never asks the viewer to want anything. No person is at risk, and the lender, the most important character, is never introduced.

---

## 3. The repo's own writing machinery: what it does well and what it misses

`studio/writing/lab.py` (the script lab) is a sound design:
- It uses story engines, a cold-open tournament across 8 lenses, and two section variants judged by a panel.
- It runs a punch-up pass and a retention scan with alternatives for weak lines.
- It measures liveliness in code.

The lenses ("the document", "second person", "a person under pressure") are exactly the three bets used here. Gaps we hit while doing this by hand:

1. **The panel grades its own homework.** The same model family writes and judges, with no external signal, so "keep_watching" scores are vibes. Calibrate them against real retention curves:
   - our own YouTube Studio exports once episodes are live;
   - TubeLab transcripts of outlier videos as positive examples.
2. **No causality check.** `liveliness()` measures rhythm, repeated openers and AI tells. Add:
   - a count of sentence-initial "Then" or "And then" versus "But", "So" and "Therefore" at section starts;
   - a flag when two consecutive sections start in chronological order with no question open.
3. **No re-hook clock.** Retention is scored line by line, never in seconds. Add a check that some line typed re-hook, reversal or question lands every 45 s or less at the channel wpm.
4. **Number density.** Flag more than 2 figures within any 10 s window. Lines 17–19 of the current script would fail this check.
5. **Title payoff check.** Nothing verifies that the title's key noun ("bank") is paid off after the midpoint.
6. **Budget mismatch.** `ChannelBible.pacing.runtime_minutes` is [12, 20] and `WPM = 155`. EP01 is a 3–4 minute piece, so `word_budget` would ask for about 2,500 words. Episode-level overrides are needed.
7. **Caption parity.** `make.py` requires the display text to have the same sentences as the spoken script, but the writing lab never produces the display version.
   - Add a generator plus an assertion that the sentence counts are equal.
   - Note the splitter `(?<=[.?!])\s+`: a sentence ending in `."` does not split. `final_display.txt` therefore puts the period after the closing quote (`history".`), and the counts were verified at 60 = 60.

**TubeLab `youtube-research-skills` (read only; nothing was run, because it needs a paid MCP)**

What is useful here:
- **`script-breakdown`'s beat taxonomy** (hook, promise, stakes, open loop, proof, re-hook, mini-payoff, payoff). We adopted it in `beat_sheets.md`.
- **Its method.** Pick outlier videos by ratio, not raw views. Compare a winner's opening with a weak video from the same channel. Quote the hook verbatim.

The next step that would pay off: run `script-breakdown` on 3 outlier business explainers under 300K subscribers (Modern MBA, How Money Works, Business Casual are candidates) and fold the shared layout into `lab.py`'s outline prompt. Transcript reads are free in TubeLab, but searches cost credits, so this needs the owner's account.

---

## 4. Sources used

**Filings (www.sec.gov)**
- United 8-K 2020-06-15 and Ex. 99.1 investor presentation (read directly for this lab).
- Q2 2020 earnings release.
- 8-K 2020-05-12 (Kirby to become CEO at the May 20, 2020 annual meeting).
- 8-K 2020-05-22 (Kirby "transition to the role of CEO").
- All other figures are from `docs/research/episodes/airline_bank_factbase.md`.

**Craft**
- Parker and Stone, "but/therefore": Cracked and The Hustle articles above; No Film School on Tony Zhou.
- Loewenstein (1994), curiosity gap.
- MrBeast production guide coverage: Simon Willison, Tubefilter.
- TubeLab `script-breakdown` SKILL.md (local clone).
- The repo's `fixtures/channel_business.json` voice profile and `fixtures/quality_bar.json`.

**Not used**
- No verifiable first-party description of Wendover's or Johnny Harris's writing process turned up, so none is claimed.
- kirkland.com and ifre.com were unreachable from this session (network policy).
