# Writer's notes: script_lab_v3

One author, one voice, no committee. I wrote the draft by hand, read it aloud in my head, revised it four times, and after each round revised against blind judges.

## The files

| File | What it is |
|---|---|
| `final.txt` | Spoken script: 1,375 words, numbers in words |
| `final_display.txt` | The same 102 sentences with numerals. Verified: equal sentence counts under the `studio.craft`, `script_engine` and `make.py` splitters, and every sentence pair aligns with `studio.captions.time_display_words` |
| `beats.md` | Beat sheet: timestamps, Stage scene per beat, Money Pipe states S1–S9, turn and humour clocks, audio cues, mid-roll points |
| `facts.md` | Every claim mapped to its source, with inferences flagged |
| `ab.md`, `ab_runs/`, `ab.py`, `costs.jsonl` | Blind A/B record, raw verdicts, harness, cost log |

## Length and economics

- **Runtime:** about 9:10 at 150 wpm without pauses, about 9:30 with the planned silences, and about 8:35 at the house rate of 160 wpm.
- **Mid-rolls:** it clears the 8-minute line. The two candidate points are after the drinks-cart button (about 3:32) and after the Kirby beat (about 6:48).
- **The length is earned, not padded.** Each extra minute over the old 3:53 carries a scene or a turn the old script didn't have:
  - the clock;
  - the jets sold before delivery;
  - the self-rental;
  - the non-compete;
  - the line;
  - "members twice";
  - the second creditor.

## The angle and the spine

The angle is A1, "The Day United Pawned Its Frequent Flyers". It is people-led: a new CEO, day 23, a ticking cash clock, three named banks, and the viewer's own name on the collateral list by 0:45.

**The question ladder:**

| Step | What the viewer wants to know | Where it is answered |
|---|---|---|
| 1 | Why would Goldman lend against a coupon program? | price tag → clock → paradox → the swipe → 2008 → "a central bank, with a drinks cart" |
| 2 | What did Kirby have to promise? | the lender's fears → box → rent and sweep → "United owned the landlord" → tripwire → "the pawnshop had thought of everything" |
| 3 | **Midpoint flip, ~55%:** "Almost everything." | The one thing left loose, and sold as a feature, is what your miles are worth. The episode's Line Item is the "full discretion" sentence. Members show up twice, as collateral and as a cost. |
| 4 | Payoff | Yes, $6.8B → Kirby's boast (with Flag K handled aloud) → copycats ($26B) → repaid early → "nobody built them a vault" → the second creditor is you → the thesis of what miles are → callback to day 23 |

**The takeaway the viewer keeps:** *your miles are an IOU from an airline, written in a currency it prints, redeemable at a rate it sets on the day you spend them.* That is a description, not advice. The narrator never tells anyone what to do with their miles.

## What I kept, what I took, what I left out

- **Kept from the OLD script**, which wins on ear:
  - "A central bank, with a drinks cart". It is the lab's best joke, now with a two-line set-up.
  - "The banks said yes, and then some".
  - The swipe illustration (2¢/1¢/"a fifty percent profit"/one in seven).
  - The 2008 −19%/−2% proof.
  - The −97%/+80% paradox.
- **Fixed from the OLD script**: three things judges flagged repeatedly.
  - **"Honest footnote".** It is gone. The cancelled-awards refund is now part of the mechanism ("the money for award seats started flowing the other way").
  - **The announced "first/second/third answer" list** became a question ladder.
  - **The unmarked Kirby link.** The inference is now said aloud: "He doesn't say which deal he means. The first one his report lists is the miles."
- **Taken from v2**, its genuinely fresh material:
  - the Cayman company holding the brand, data and the word "Premier";
  - the daily sweep;
  - "full discretion" read as the Line Item;
  - "nimbly control redemption costs";
  - shutdown as a default;
  - the copycats at about $26B;
  - $7.8B owed to members, more than the loan;
  - "I won't guess" on the collateral.
- **New in v3**, all from the filings already in the dossier:
  - **the clock**: $28K a minute; $5B buys about 4 months; $6.8B is nearly 6 months of "runway";
  - **the 22 Boeing jets** sold before delivery and leased back (Q2 release);
  - **United owned its own landlord**: the Cayman company is "indirectly wholly-owned by MPH", so United rented its own program from itself;
  - **the non-compete**: any new loyalty program had to be pledged too;
  - **"members show up twice"**, as collateral and as a controllable cost.
- **Left out on purpose** (each costs the ear more than it pays):
  - covenants, DSCR tests and the waterfall rungs;
  - the 20% guaranteed margin;
  - the $1.4B a year × 30 termination payment;
  - Wilmington Trust;
  - "MPH" (the quote is read from "full discretion" onward);
  - v2's cage/napkin frame. Judges said it was repeated; here it appears once, as the payoff.
- **Never said:**
  - that member data was released after repayment (NEEDS SOURCE);
  - that lenders accessed member data;
  - "appraisers";
  - "worth more than the airline";
  - a Chase-only figure;
  - that United was "first" (only "pitched it as the first deal of its kind").

## Inferences, and how the narration marks them

| Inference | How it is handled |
|---|---|
| Kirby's "largest debt financing deal" means MileagePlus | Said as an inference. The on-screen release puts the quote and the $6.8B bullet in one frame. |
| The discretion helped the banks say yes | "No filing I've read says that's why the banks said yes. United just made sure it was on the list." |
| What became of the Cayman company | "the filings I've read don't say, so I won't guess." The Money Pipe greys the box rather than opening it. |
| "United still decides what each one is worth" (present tense) | Rests on the 2020 deck plus United setting award prices. See facts.md P24. |

## Lint

`from studio.craft import lint` on `final.txt`:
- **0 problems**: no banned phrases and no pattern over its cap.
- **Rhythm:**

  | Measure | Value |
  |---|---|
  | Sentences | 102 |
  | Mean words per sentence | 13.5 |
  | Stdev | 7.3 |
  | Long sentences | 20 |
  | Max fragment run | 1 |
  | Questions per minute | 0.23 |

- **Pattern hits:** exactly one, `contrastive_negation` (cap 1), used on purpose at the midpoint: "one power wasn't treated as a risk at all. It was a selling point."
- No "Not X. Not Y.", no sentence-initial "Then", no announced numbered answers.

## Blind A/B: the short version

Full detail is in `ab.md`.

| Comparison | Overall | Would watch to the end | Notes |
|---|---|---|---|
| vs OLD final, 4 runs | **18:6** | 20:4 | Entertainment 22:2, takeaway 24:0. Still loses ear 10:14 and value per minute 9:13 to the 4-minute cut. |
| vs v2 final, 2 runs | **11:1** | 10:2 | Ear 12:0 and value per minute 12:0. Loses originality 1:9 and trust 3:6. |

## Known weak spots

Judge notes that survived the last round, with fixes for the edit stage:

1. **The cash-flow mechanism (P08, "its bills slowed down faster … flowing the other way").** It is the most-cited ear snag in the final runs.
   - The picture must carry it: Money Pipe S2 reverses the outflow arrows on the word.
   - If the narrator read-through still drags, cut "Less money came in, and the money for award seats started flowing the other way." The paragraph stands without it.
   - I did not make this cut because it is untested against the judges.
2. **The rent/landlord stretch (P12)** asks the ear to hold four entities: program, Cayman company, lenders, United. The valve and ownership-line animation is what makes it land. Do not cover it with B-roll.
3. **The Kirby caveat (P18)** still reads as a document parse to one judge. It is the price of not overstating Flag K. Keep it, and make the frame show both lines.
4. **The copycat paragraph (P19)** reads to Gemini as a detour. It is the "escalate scale" beat. The pull-back to three diagrams is what keeps it from being a number run.
5. **The open is chronological** ("On the twentieth of May…"). Grok prefers the old math-first open.
   - Frame 0 must move (parked jets plus the ticking counter).
   - If a test thumbnail is the $22B-vs-$11.5B comparison rather than "Day 23", move P04 directly after P02. The order of P01 and P02 stays.

## Next steps that would move it further (not done here)

- **Voice.** Run a narrator read test on P01–P04 (the first 75 s) with 2–3 voices. This script needs a voice that can do dry: the asleep, landlord, nimbly and boast beats die in a flat read.
- **Real retention curve.** Calibrate against the real retention curve once it exists. These judges are proxies, and they disagree with each other more than with themselves.
- **Monetisation.**
  - The narrator is a storyteller reading filings, not a finance expert. There is no advice, and no invented persona (HOUSE_CRAFT §5).
  - The generated plates (drinks-cart banknote, Cayman door, pawnshop counter) show no real people or brands.
  - Kirby and the jets need licensed real photos (rights ledger).

## Cost

- **OpenRouter spend:** $1.575 of the $4 cap, over 40 calls (some are validation retries).
- **By judge:** GPT-5.5 $0.632, Gemini 3.1 Pro $0.333, Grok 4.7 $0.610.
- **Per comparison:** about $0.27 (6 verdicts).
- Logged per call in `costs.jsonl`.
