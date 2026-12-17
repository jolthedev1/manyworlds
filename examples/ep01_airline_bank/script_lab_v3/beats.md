# Beat sheet: "The Day United Pawned Its Frequent Flyers" (script_lab_v3)

**Basics**
- **Words:** 1,375.
- **Timing:** timestamps are estimated at 150 wpm and exclude pauses. That gives about 9:10 of speech, or about 9:30 with the planned silences.
- **House rate:** at 160 wpm it is about 8:35. Either way it clears the 8-minute mid-roll line.
- **Full text:** each beat is a paragraph of `final.txt`. The first words are quoted here.

**Packaging**
- **Title:** The Day United Pawned Its Frequent Flyers.
- **Thumbnail:** a MileagePlus-style card paper-clipped to a commitment letter dated June 12, 2020, with a day-counter stamp reading "Day 23."
  - Use the LINE ITEM lock-up.
  - The highlighted line is "member name and contact information, MileagePlus numbers".
- **Click confirmation:** "Day 23" and "frequent flyer program as collateral" both land by 0:25.

## The visual spine: the Money Pipe

One diagram, built once in act 2 and then only modified. It is never redrawn.

**Tokens**

| Actor | Token |
|---|---|
| United | engraved seal |
| Chase and partners | banknote |
| Lenders | ledger |
| MileagePlus | node, drawn as a reservoir |
| Member | card |

**Colour rule (Stage rule 2).** The Stage has one accent, so tokens are told apart by shape and engraving, in cream. The accent always marks the thing the sentence is about, and from the midpoint that is the member card. This replaces HOUSE_CRAFT's blue/green/red token colours, which break the one-accent rule.

**States** (each state adds to the last):

| State | When | What the pipe shows |
|---|---|---|
| **S1 Machine** | P07 | Swipe → banknote (Chase) → MileagePlus reservoir → seal (United). Pipe thickness is flow. A second inlet comes from United flights. An outlet runs from the reservoir to United, labelled "award seats, 1¢". |
| **S2 Pandemic** | P06/P08 | The "flights" inlet dries to a trickle (−97%). The partner inlet halves. The outlet **reverses direction**: arrows flip and cash flows back from United. The reservoir level still rises (+80%). |
| **S3 Box** | P11 | The reservoir's contents (name tag, data rows, the word "Premier") lift into a box with a Cayman flag, which docks beside the pipe. |
| **S4 Rent and sweep** | P12 | Every inflow now passes the box. A valve stamped DAILY diverts it to the ledger first, and a thin remainder returns to the program. A dotted ownership line then draws from the box back to United's seal, which is the "United did" reveal. |
| **S5 Tripwire** | P13 | An accent thread crosses the "shut down" exit, labelled DEFAULT. A second door, "new program", is chained to the same ledger. |
| **S6 The loose part** | P14–P16 | One component stays unlocked: a dial on the outlet labelled "what your miles buy", engraved FULL DISCRETION. The member card (accent) appears twice: inside the box (collateral) and at the dial (cost). |
| **S7 Copies** | P19 | The camera pulls back. The diagram duplicates three times (United, Delta, American), each with its own Cayman box. The three valves sum on a counter to about $26B. |
| **S8 Repaid** | P20–P21 | The ledger detaches and slides off the frame. The Cayman box **goes grey**, neither opened nor removed (the collateral release is unknown, so the picture claims nothing). |
| **S9 What's left** | P22–P24 | A gauge labelled "owed to members: $7.8B" stands at the reservoir. The dial is still there, still unlocked. The final frame holds on the dial and the member card. |

**Home base: the document desk.** Every chapter opens or closes on a `doc_quote`, and the highlighter sweeps on the spoken words.

## Beats

### Chapter 1: Day 23 (0:00–1:01)

**P01** (0:00–0:18) "On the twentieth of May, twenty twenty, Scott Kirby became chief executive…"
- **Frame 0 moves:** a slow lateral dolly along parked United jets. A `photo_prop` if the licensed archive photo is low-res; full-bleed if it is at least 1600 px wide.
- **"forty million dollars of cash a day":** `hero_number` $40M, pill "CASH BURN · Q2 2020", sub *averaged per day*.
- **"twenty-eight thousand dollars a minute":** carry `figure` → a `hero_number` with a **live counter** ticking up at $463 a second.
  - The counter persists as a small chrome element through chapter 2. This is the ticking clock.
  - "Including the minutes he spent asleep" plays as an ironic cutaway: the counter keeps ticking over a dark frame.
- **Kirby:** `portrait_frame` for Kirby when he is named (licensed photo, B&W). Pills: "CEO from May 20, 2020".

**P02** (0:18–0:50) "Twenty-three days into the job…"
- **Day counter:** a `hero_number` with `text` running 1 → 23, landing on "twenty-three".
- **The commitment:** `doc_quote` from the June 15 8-K with three bank names. Highlight "a term loan facility of up to $5.0 billion". Use the real page as a `thumb`.
- **"never carried a single passenger":** whip to `photo_prop`, a MileagePlus card (own photo, or a generic card with no logo).
- **The list:** `doc_quote` "member name and contact information, MileagePlus numbers … accrual and redemption history". The highlighter crawls the line as it is read.
- **"you were part of the collateral":** hold the quote, push in 4% and dim the music. This is the **stakes beat** at 0:45.

**P03** (0:50–1:01) The question.
- The document desk, empty, with the commitment letter centred.
- Ghost words: GOLDMAN SACHS.
- No new graphic. Let the question breathe.

### Chapter 2: The price tag and the clock (1:01–2:05)

**P04** (1:01–1:26) "United's first answer was a price tag."
- **The math:** `doc_quote` Item 8.01 "Multiplying MPH 2019 EBITDA by a factor of 12 … approximately $21.9 billion". The screen says EBITDA while the narration says "earned".
- **The comparison:** two-bar `comparison`, $22B "MileagePlus, by United's math" vs $11.5B "all United shares, June 12". Bars land on their spoken words.
- **"nearly twice":** carry the $22B bar to a `hero_number` "1.9×", sub *by United's own arithmetic*.

**P05** (1:26–1:49) "his clock was loud"
- The **clock counter** returns, large.
- **"twenty-two Boeing jets":** a `photo_prop` of a 787 or MAX in Boeing livery (licensed). Pill "sold, then leased back".
- **"five billion dollars buys about four months":** a hero bar that drains like a fuel gauge from 125 days to 0 in about 3 s.

**P06** (1:49–2:05) The paradox.
- **"ninety-seven percent":** `hero_number` −97%, pill "MILES EARNED FLYING · APR–MAY 2020".
- **"went up":** `whip` to `hero_number` +80%, pill "PROGRAM NET CASH FLOW".
- **[SILENCE 1.0 s]** after "By about eighty percent." The music drops out.

### Chapter 3: The machine (2:05–3:32)

**P07** (2:05–2:42) "follow one swipe"
- **Build the Money Pipe, S1, on the Stage.** A real card swipe (stock or own footage) matches on shape into the card token.
- **Prices:** 2¢ and 1¢ appear as engraved coin tokens on the pipe segments.
- **"a fifty percent profit":** a slide caption, as a `doc_quote` thumb of the illustration slide labelled "illustrative".
- **"one mile in seven":** a row of seven mile tokens. One fades and never moves. This is the humour beat, "nobody comes to collect".

**P08** (2:42–3:10) "its bills slowed down faster"
- **Money Pipe S2.** Inlet halves.
- **"flowing the other way":** the outlet arrows reverse, and the reservoir level rises.
- **Do not add figures here.** The pipe carries it.
- Known weak spot by ear (see notes). If the read-through drags, the picture must do the work.

**P09** (3:10–3:32) "it had held up before"
- Two short bars: −19% vs −2%, each landing on its word.
- **"A central bank, with a drinks cart":** an ironic cutaway. An `illustration_plate` of an engraved-style banknote whose vignette is an airline drinks trolley.
  - Generated, with no brands. The house push applies.
- **MID-ROLL 1 candidate:** after the button, at about 3:32.

### Chapter 4: The vault (3:32–5:04)

**P10** (3:32–3:56) "Now sit in Goldman's chair."
- A POV push into the document desk from the lender's side.
- The four fears appear as four engraved "exits" around the reservoir on the pipe: devalue, move money, shut down, bankruptcy. Each one lights as it is said.
- This plants the bomb under the table: every exit is an open door.

**P11** (3:56–4:18) "built like a vault"
- **Money Pipe S3.** The valuables lift into the Cayman box.
- **The trademark:** `doc_quote` of the licence IP list, highlighting "Premier".
- **Cayman:** `illustration_plate`, an empty brass-plaque office door on a tropical street. Generated, no brands, no text beyond a generic plaque.

**P12** (4:18–4:48) "rent all of it back"
- **Money Pipe S4.** The DAILY valve stamps on the word "every day". The ledger fills first and a trickle returns.
- **"And who owned the company in the Caymans? United did.":** the ownership line draws on "United did". A `whip` is allowed here: it is a reveal.
- **"standing at the till":** the ledger token slides behind the valve like a cashier.

**P13** (4:48–5:04) "Last, the tripwire."
- **Money Pipe S5.**
- **The default clause:** `doc_quote` "Exit, termination or cancellation of the MileagePlus program". This is the episode's second line item.
- **"the pawnshop had thought of everything":** a short `illustration_plate`, a pawnshop counter with a ticket stub. Generated, no brands. Each fear-exit from P10 is now shown locked.

### Chapter 5: The line (5:04–6:10): the midpoint reversal, at about 55%

**P14** (5:04–5:36) "Almost everything."
- Hard cut to silence, then the camera finds the one unlocked dial (**S6**).
- **"This is the line.":** `doc_quote` with the full sentence. The highlighter sweeps "full discretion" first, then "the value of these awards". The narrator slows to about 120 wpm. **This is the episode's Line Item and the thumbnail candidate.**
- **"more miles on busy days, fewer on quiet ones":** the dial nudges both ways.

**P15** (5:36–5:49) "nimbly"
- `doc_quote`, Key Highlights item 5, highlighting "nimbly control redemption costs".
- On "'Nimbly' is doing a lot of work", the word "nimbly" alone holds in the accent for 1 s. This is the joke beat.

**P16** (5:49–6:10) "members show up in this deal twice"
- The member card (accent) duplicates: one copy flies into the box, the other sits at the dial. Use `carry` with the card as the shared element.
- **The honest limit:** a quiet `doc_quote` caption. The narration says it; no graphic claims it.

### Chapter 6: Yes (6:10–6:48)

**P17** (6:10–6:29) "and then some"
- `hero_number` rolls $5B → $6.8B (`count: roll`). Pill "CLOSED JULY 2, 2020".
- **"nearly six months of runway":** the fuel-gauge bar from P05 returns and refills to 170 days. This is a callback; carry the bar.

**P18** (6:29–6:48) Kirby's boast.
- `portrait_frame` Kirby again (the same photo, for continuity).
- **Flag K, mandatory:** a `doc_quote` of the Q2 release showing his quote **and** the "$6.8 billion in financings secured against MileagePlus" bullet in the same frame. Highlight the quote on "boast" and the bullet on "the miles".
- **MID-ROLL 2 candidate:** after "the miles", at about 6:48.

### Chapter 7: Copies (6:48–7:22)

**P19** (6:48–7:22) "Its rivals took the hint."
- **Money Pipe S7.** The camera pulls back and the diagram duplicates.
- **Delta:** `doc_quote` "declined by less than 5%". Put the redemptions figure (−78%) and the Amex figure (−<5%) on the Delta copy's two pipes.
- **"the cards hardly noticed":** the Amex pipe stays thick while the flights pipe is thin.
- **"three companies in the Caymans":** three Cayman boxes in a row.
- **Total:** a counter lands on $26B.

### Chapter 8: The other creditor (7:22–9:10)

**P20** (7:22–7:47) "United paid it all back early."
- **Repayment timeline:** a `timeline` from July 2020 to June 2027, with a marker at July 7, 2025 and the gap labelled "~2 years early".
- **The 10-K line:** `doc_quote` "all indebtedness secured by the MileagePlus assets have been fully repaid".
- **"so I won't guess":** **Money Pipe S8.** The box goes grey. No padlock animation.

**P21** (7:47–8:00) "nobody built them a vault"
- The ledger exits the frame. Hold on the pipe with nothing guarding the outlet.
- **[SILENCE 0.8 s]**

**P22** (8:00–8:26) "If you have miles, it's you."
- **The viewer's own object:** a phone showing a miles balance. Generic UI, no United branding unless licensed.
- **"seven point eight billion":** `hero_number` $7.8B, pill "OWED TO MEMBERS · END 2025".
- **"more than the lenders ever lent":** carry the $7.8B into a bar beside $6.8B.

**P23** (8:26–8:48) "here's what your miles actually are"
- **Money Pipe S9**, full diagram. The three locks light in turn on "company in the Caymans, a daily sweep and a tripwire".
- **"a line in a pitch deck":** cut back to the P14 `doc_quote`, already highlighted, so "full discretion" returns as the same object. Use `carry` with the `highlight` slot.

**P24** (8:48–9:10) Callback.
- The day counter from P02 returns and lands on 23, then dissolves into the member card on the stage.
- The last image is the first image changed: the card, the unlocked dial, and the commitment letter now greyed.
- **"United still decides what each one is worth":** the dial turns a notch on its own.
- **[SILENCE 1.0 s]**, then the end card.

## Turn clock

Turns per the house reveal cadence. The maximum gap between turns is under 40 s.

| Time | Turn |
|---|---|
| 0:18 | collateral = the frequent flyers |
| 0:45 | you |
| 1:01 | $22B vs $11.5B |
| 1:40 | jets sold before delivery |
| 1:49 | −97% / +80% |
| 2:05 | 2¢ / 1¢ |
| 2:42 | outflow reverses |
| 3:20 | drinks cart |
| 3:32 | lender's chair |
| 3:56 | Cayman |
| 4:35 | United owns the landlord |
| 4:48 | tripwire |
| 5:04 | "Almost everything" |
| 5:49 | members twice |
| 6:10 | $6.8B |
| 6:29 | boast |
| 6:48 | copycats |
| 7:22 | repaid early |
| 7:47 | second creditor |
| 8:00 | you |
| 8:26 | IOU thesis |
| 8:48 | callback |

## Humour beats

| Time | Beat |
|---|---|
| 0:15 | asleep |
| 1:40 | jets |
| 2:38 | nobody comes to collect |
| 3:28 | drinks cart |
| 4:40 | landlord / till |
| 5:00 | pawnshop |
| 5:45 | nimbly |
| 6:25 | runway |
| 7:10 | cards hardly noticed |
| 7:45 | won't guess |

That is roughly one every 40–60 s.

## Audio cues

- **Music.** One cue per chapter. Drop to silence at P06 (+80%), at P14 ("Almost everything"), at P21, and at the end.
- **House motif.** At 0:00, at P14 (the midpoint) and at P24.
- **SFX.** Diegetic and sparse:
  - a paper slide on every `doc_quote`;
  - one stamp on the DAILY valve;
  - a cash-register "ching" reversed on the P08 outflow reversal;
  - a soft lock click on each lock in P11–P13.
