# Script audit: why our scripts read as cookie-cutter, and the system that would fix it

*2026-12-18. An audit with no code changes. Companion file: [`ep02_rewrite_first90s.md`](ep02_rewrite_first90s.md).
Experiments: 135 OpenRouter calls, $0.68 (§2.6). The network allowed web search but blocked page reads on most hosts
(eqbench.com, tubefilter.com, werd.io), so research claims come from search excerpts plus two repositories read directly from GitHub
(EQ-bench/creative-writing-bench, lechmazur/writing). Each claim is marked with its source.*

---

## 0. Verdict

**ep02 (written by hand) is a competent B; the automated pipeline's script is a D.** Neither is close to the best channels in the niche. The owner's complaint is right, and the cause is structural, not stylistic.

What the system optimises:
- **It writes essays with a story inside them, not stories with an argument inside them.** The default pipeline (`studio/script_engine/author.py`) makes one whole-script draft from a beat sheet written at `effort="low"`, under a long list of *prohibitions* (EAR_RULES, banned phrases, rhythm lint). It is never asked for the things that make a story: a protagonist's want and the pressure on it, set pieces, a loop ledger, a reveal schedule, planted payoffs.
- **The quality bar is "beat a generic script".** That bar is too low to discriminate. Every draft we have tested wins it (ep02 d1 8:0, d3 8:0, pipeline d1 5:0), including the pipeline script that then failed our own rubric at 6.83. A gate that everything passes is not a gate.
- **The house rules have become the house template.** ep01, ep02 and the pipeline script share a skeleton, and the same signature lines recur (§1.4). A viewer who watches two episodes will hear the machine.

The good news:
- research, the fact gate and the visual-spine idea are genuinely strong;
- the best craft machinery we own (cold-open tournaments, section variants, a line-level retention scan in `studio/writing/lab.py`) already exists, but it is not on the default path.

### The 10 findings that matter most

1. **The gate is a strawman gate.** "Win ≥75% of blind verdicts against a deliberately generic script" passes everything. It must become *beat the current champion and the calibrated gold set* (§4.7).
2. **No character engine.**
   - ep02's protagonist disappears from 0:54 to 2:46 (1:52 with no Rothstein).
   - The antagonist side, American's revenue-integrity team, is faceless, although the press names its lead (F25).
   - Rothstein has one line of interiority ("kind of took hold of me").
   - The pipeline script has no protagonist at all (people_stakes 5.0); the angle gate now catches that, but nothing *builds* a character.
3. **Loops open late, close early and are not tracked.**
   - ep02 asks its central question at 0:45 and answers it eight words later ("With one paragraph in a contract").
   - It opens about 2 loops in the first 90 s; the rewrite opens 7 (staggered).
   - `house_craft.yaml` caps open loops at 2, which is the wrong rule: top channels *nest* loops. Nothing in code tracks opens and closes.
4. **The best material arrives late, compressed and unplanted.**
   - Bag Rothstein (5:49), the salesman's promise about what counted as fraud (a subordinate clause at 7:36), the investigation (4:34) and "the public was smarter than we were" (2:03) are the four best things in ep02.
   - Each is told in summary, none is staged as a scene, and Bag is never set up.
5. **Lectures where scenes should be.** ep02 0:54–2:46 and 3:50–4:34 and the pipeline script 1:05–3:22 are mechanism exposition with no person, place or decision. The judges flagged these stretches as the first click-away every time, and they are the predicted drop zones.
6. **Same skeleton, same lines, same thesis, three times.** "Now sit in Goldman's chair" / "Now sit in Dimon's chair"; "If you have miles, it's you" / "If you have miles, you hold the other kind of promise"; "the filings I've read don't say" / "the record I've seen doesn't say" (twice); "a central bank, with a drinks cart" / "a currency with one central bank and no voters". All three end on *the issuer decides what your points are worth*. The honesty clause, a good idea once, is now a tic.
7. **LLM judges are fine at ordinal picks and useless at absolute numbers, and we use the absolute numbers.**
   - In our test, four judges agreed 100% on clear pairs and were order-consistent on 43 of 45 round-robin pairs.
   - Their "% still watching at 30 s" for the *same* opening ranged from 42 to 97.
   - The house rubric's absolute 1–10 scores gave ep02 8.17 ("passed"); an anchored rubric gives it 6.1 (§2.1). The judge role list is also stale (§4.6).
8. **Benchmark leaders are not automatically our best writers.**
   - GPT-6.3 Astra is #1 on the largest pairwise fiction benchmark (Lech Mazur's), yet came last (1/26) at writing our cold open from the same brief.
   - Claude Fable 5.2 (#3 there) won the model field (23/34).
   - **All five frontier models spent the episode's whole angle in the first 90 seconds** (the info-dump hook). Model choice matters less than *what the writer is allowed to reveal, when*.
9. **There are four overlapping script systems, and the end-to-end `studio.make` path uses the oldest one.** `make.py` calls `writers_room.run`, which uses `agents/creative.py` or `writing/lab.py`, not the "default" `script_engine` single-author pipeline the docs describe. The two produce different artifacts: `DirectedScript` vs `final.txt` (§5).
10. **The script carries no visual direction.**
    - The pipeline's `Draft` schema forbids stage directions.
    - Beats carry only a `spine_state` id.
    - ep02's visual plan (`visuals.md`, `beats.md`) was written by hand after the fact.
    - The editor needs a per-line directed script (engine, on-screen text, spine transition, SFX, delivery); the house rules even ask for `[CUT:]` and `[SILENCE]` marks that the schema then forbids.

---

## 1. What exists today

### 1.1 Scripts produced

| Script | How it was made | Words / runtime | Status |
|---|---|---|---|
| `examples/ep01_airline_bank/script_lab_v3/final.txt` (Kirby / MileagePlus) | Single author, by hand, blind A/B vs v1 and v2 | 1,375 / ~8:50 | Best of ep01 (v1 `script.txt` was a 3:53 explainer) |
| `examples/ep02_aairpass/script_lab/final.txt` (AAirpass) | Single author, by hand, d1–d5, blind A/B vs generic and vs own drafts, fact gate | 1,482 / ~9:35 | Best script we have |
| `examples/pipeline_runs/how_cash_payers_fund_card_rewards/final.txt` | The automated pipeline, end to end, no hand edits | ~1,450 / ~9:20 | NEEDS_REPAIR (rubric 6.83, no protagonist, drifted off topic) |
| `examples/pipeline_runs/..._v2/` | Automated, current rules | none | Stopped in script research (angle chosen; no draft) |

### 1.2 Script systems in the code (map)

| System | Files | What it does | Used by |
|---|---|---|---|
| v1 "creative agents" | `studio/agents/creative.py` (HOUSE_RULES, STORY_ARC, `draft`, `pick_best`, `edit_review`, `direct_voice`) | Outline, then N drafts with "angles", pairwise pick, edit review, voice direction to `DirectedScript` | `studio/writers_room.py`, when the channel bible has no voice |
| v1.8 "script lab" | `studio/writing/lab.py` | Story-engine readings, **8-lens cold-open tournament**, section-by-section writing with 2 variants each, punch-up, **line-level retention scan**, liveliness metrics | `writers_room.py`, when the bible has a voice; this is the `studio.make` path |
| v2 "committee" | `studio/script_engine/engine.py` (+ `schemas.py`, `voice.py`, `pairs.py`) | Angle tournament, story bible, hook options, punch-up passes, persona table read, A/B | Only behind `--committee`; lost its blind tests 0–3 twice |
| v3 "single author" (documented default) | `studio/script_engine/author.py`, `angle.py`, `coverage.py`, `runtime.py`, `studio/factcheck/` | Angle, then research, beats, one draft, a generic baseline, A/B against it, revise, lint, rubric, fact gate | `python -m studio.script_engine run`; produces `final.txt`, not a `DirectedScript` |

The v3 pipeline won its argument against v2 because *one strong author beat a committee*. That conclusion was right, but the team then threw out the *structure* along with the committee. The fix is not more committee. It is one author working inside a much richer **story architecture**, plus tournaments only at the few moments that decide retention (§4).

### 1.3 What the current machinery gets right (keep)

- **Angle stage.** The saturation search, the "what they missed" framing, the protagonist gate and the "is it taken?" check. This is better than most channels' process.
- **Fact discipline.** The facts file with status labels, the do-not-say list and the fact gate with figure checks. For example, it correctly killed "London for lunch".
- **The single evolving spine diagram** (Money Pipe, Forever Scale) as the visual engine. It is a genuine differentiator, but it needs to be *written into* the script (§4.9).
- **Cross-family blind pairwise judging, both orders.** The method is right; the opponent and the calibration are wrong.
- **Checkpointing, spend ledger, cassettes and status semantics.** These are solid engineering.

### 1.4 The template, made visible

The three finished scripts share one shape:

```
date-led cold open with a named executive or customer at a place
  → "So why/how …?" central question by 0:45 (+ "the one you probably hold")
  → flashback/mechanism lecture (0:55–3:00)
  → "Now sit in X's chair" / "Think of it as…" analogy beat
  → a document line read aloud as the reveal ("full discretion", "if American determines", "96 percent")
  → fairness clause ("In fairness…", "give the airline its argument", "Fairness to the evidence…")
  → honesty clause ("the record I've seen doesn't say")
  → "If you have miles / a card, …" second-person stake
  → aphorism + callback to the opening image
```

Signature lines that recur verbatim or near-verbatim: "Now sit in ___'s chair" (ep01, pipeline); "If you have miles, …" (ep01, ep02); "the filings I've read don't say" / "the record I've seen doesn't say" (ep01, ep02, pipeline); the central-bank metaphor (ep01, pipeline).

The ending thesis is the same three times: *the issuer still decides what each promise is worth.* The house craft explicitly warns against "the same template at high cadence" (monetisation guardrail), and the rules themselves produced one.

---

## 2. Part 1: line-level critique

### 2.1 The rubric (anchored; replaces unanchored 1–10)

The current `critic_rubric` asks LLMs for an absolute 1–10 per dimension, with no anchors. That inflates: ep02 scored 8.17 and "passed". Below is the rubric I used: weights, with what a 3, a 6 and a 9 look like, so a score means the same thing twice.

| # | Dimension (weight) | 3 | 6 | 9 (best-in-niche) |
|---|---|---|---|---|
| 1 | Hook and promise, 0–30 s (.10) | Topic statement or a scene with no question | A scene plus a question, but the question is answered at once or its stake is vague | Image, then a dissonant detail, then a question with an edge; the click paid by 20 s; the viewer who "knows this story" told why to stay |
| 2 | Curiosity architecture (.12) | One question, answered in order | A central question plus a few local ones; long stretches (>60 s) with nothing pending | A nested ledger: there is always ≥1 open question; a new or raised question every 30–60 s; payoffs staggered; the biggest payoff late; plants for every reveal |
| 3 | Causality, "but/therefore" (.08) | Chronology ("in 1990… by 1993…") | Mostly causal, with "and also" detours | Every beat is a BUT or a THEREFORE; no beat could be deleted without breaking the next |
| 4 | Character (.12) | Institutions and nouns | A named protagonist with a goal, seen from outside; a faceless antagonist | Want, pressure and a choice; a moment of interiority from the record; the antagonist personified with its best argument; the viewer seated in a decision |
| 5 | Scenes and set pieces (.10) | All summary | 1–2 moments in scene | 3–5 staged set pieces (place, time, people, an object or document, a turn) carrying the act breaks |
| 6 | Escalation and turns (.08) | Flat | A midpoint turn; uneven escalation | A value shift in every sequence (McKee); scale escalates; a false resolution before the real one |
| 7 | Specificity and proof (.08) | Abstractions | Concrete, with some documents | Odd, exact detail (the 93 cents) and the document on screen at each claim |
| 8 | Ear and number handling (.08) | Number fog, long clauses | Clean, with a couple of fog patches | Every number has a body; rhythm varies; there are breath points; it is followable audio-only |
| 9 | Voice and humour (.08) | Neutral reporter | Dry, with a few good lines | A persona you'd recognise blind; a laugh every 60–90 s; opinions earned |
| 10 | Visual thinking (.06) | Nothing to show | Mostly showable; no direction | Each line implies its picture; spine transitions, ironic cutaways and silences are marked |
| 11 | Ending (.05) | A recap or a moral | A callback with an aphorism | The final turn reframes the opening image; a line people quote; a series hook |
| 12 | Originality, non-template (.05) | Interchangeable with any explainer | A fresh angle in a familiar shape | A shape and moves that are unique to this story |

**Scores** (my reading; the weighted total is on the 1–10 scale):

| Dim | ep02 final | ep01 v3 | pipeline v1 |
|---|---|---|---|
| Hook | 7 | 7.5 | 4 |
| Curiosity | 5.5 | 6.5 | 3.5 |
| Causality | 6.5 | 7 | 4 |
| Character | 4.5 | 5.5 | 2 |
| Scenes | 4.5 | 5 | 2 |
| Escalation | 6 | 6.5 | 3 |
| Specificity | 8.5 | 8.5 | 7 |
| Ear | 7 | 7 | 5 |
| Voice/humour | 7 | 7.5 | 4.5 |
| Visual | 6.5 | 7 | 4 |
| Ending | 7 | 6.5 | 4 |
| Originality | 5 | 5.5 | 4 |
| **Weighted** | **6.1** | **6.6** | **4.0** |

The target for a flagship is ≥8.5 weighted, with no dimension under 7. ep01 v3 is slightly better than ep02. It has a clock ("forty million dollars a day"), a protagonist with a deadline (Kirby, day 23) and a heist-like structure ("built like a vault", "the tripwire"). That shows what a *ticking clock plus a want* buys.

### 2.2 ep02 `final.txt`, paragraph by paragraph

Times are at 155 wpm. ✅ = keep; ⚠ = problem; ✂ = cut or move.

**P01–P04 (0:00–0:54): cold open.**
- ✅ A date, a place, a man with no ticket, "He hadn't bought one in twenty-one years" (good dissonance), the letter, the central question.
- ⚠ The 22-word date run-in delays the first image.
- ⚠ "Before he could fly, an American employee handed him a letter" is reported speech, a scene told from outside.
- ⚠ **"So how do you take forever back? With one paragraph in a contract."** The question is answered eight words after it opens; the main mystery becomes a confirmation.
- ⚠ "The airline's other promise, the one you probably hold, was written very differently." "Differently" has no edge; the stake is a riddle, not a threat.
- ⚠ The accusation, *fraud*, the engine of the story, is withheld until 6:33. For six minutes the viewer doesn't know why the pass was taken, and doesn't know they should wonder.

**P05–P07 (0:54–2:03): "The pass was born in nineteen eighty-one, out of a money problem."**
- ✂ This is the classic "to understand this we need to go back" move, phrased politely. The house craft bans it ("No throat-clearing … before the first turn").
- Rothstein vanishes; the prime rate, the "loan with no interest rate" and $47K a year arrive *before the viewer wants them*.
- ✅ "A loan with no interest rate, no end date, and a lender who decided how fast he got paid back" is a terrific line. It belongs *after* the viewer has asked "why would anyone sell this?"
- ⚠ P07 stacks four offers (companion $150K, lounge, miles) in one breath: a catalogue, not a beat.

**P08 (2:03): Crandall.**
- ✅ "It soon became apparent that the public was smarter than we were" is the best irony in the story.
- ⚠ It is introduced as "Then he added the best sentence in this whole story". The narrator praising the quote spends the laugh before it lands. Let it land, then react, or don't react.

**P09 (2:23): adverse selection.**
- ✅ Keeping the named concept was right (R3 proved it).
- ⚠ The paragraph is a lecture ("Insurers have a name for this"). Show it instead: the first buyers were the people who flew most. Name it after the picture.

**P10 (2:46): Rothstein returns, after 1:52 away.**
- ✅ "Somebody at American typed the ninety-three cents." Lovely, though it would be stronger in the open (see the rewrite).
- ⚠ "after a credit for an older one" is a clause the ear has to carry for nothing.

**P11 (3:07): "And he flew."**
- ⚠ This is where the protagonist should become a person, and it is the thinnest paragraph. "He flew because a seat was open and it cost him nothing" is generic. "Kind of took hold of me" is the only interiority in the script, and it gets one clause.
- **Missed:** the July 2004 trips (18 in a month, F20, slated "on screen only") and the companion pass as a *companion*. Who sat next to him? That question is the bridge to Bag Rothstein, and it is never asked.

**P12 (3:25): Vroom.**
- ⚠ A second character with the same function, introduced with the same numbers ("close to thirty-eight million miles"). It duplicates P11 rather than escalating.
- ✂ Reduce him to one line here; give him a job later (he is revoked *first*, at Heathrow; that is suspense for Rothstein: "five months later, it was Rothstein's turn").

**P13 (3:40): "The pass was paying interest on itself."** ✅ An excellent button.

**P14–P15 (3:50–4:34): price rises, then rates fall.**
- ⚠ Number fog: $600K, $1M, 6% and $15K vs $47K in about 40 s. Judges flagged it twice as the first click-away.
- ⚠ Chronology as structure ("by nineteen ninety… by ninety-three… A year later…"). The real point is one line: *American could stop selling the pass, but not stop the passes already sold.* Keep that, and let the spine carry the rest.

**P16 (4:34): "The reckoning came in two thousand seven."**
- ⚠ The best scene in the story, an internal team quietly pulling a customer's records, is told as a report.
- **Missed:** the team lead is named in the press (F25, PRESS), and nobody at American is ever a person.
- "Counting the seats, the taxes and the miles" is a good honesty clause.

**P17 (4:53): "Think of it as the loan again."**
- ✂ A recap. The viewer has the loan; give them a *new* frame instead: the airline is now the borrower that cannot refinance.

**P18 (5:15): "It couldn't raise… couldn't put a cap… couldn't wait… So it … read the contract."**
- ✅ The strongest midpoint line in any of our scripts: a real value shift (trapped → a way out).
- ⚠ Because P04 already said "one paragraph in a contract", it lands as confirmation, not a turn. Planting it as *suspense* ("three words in it decided everything") would have made this the payoff of a promise.

**P19 (5:36): 3,009 reservations, 2,523 cancelled.** ✅ Perfect specificity. ⚠ Give it a reaction beat: what would *you* conclude, reading that log?

**P20 (5:49): Bag Rothstein.**
- ✅ "Bag Rothstein never once complained about the legroom" is the best joke we have written.
- ⚠ It is unplanted, so it is a gag, not a payoff. Planted at 0:55, it becomes the payoff of a five-minute question.

**P21 (6:17): "But give the airline its argument."** ✅ It gives the antagonist a real argument, as the house rule asks. Good.

**P22–P23 (6:33–6:56): Paragraph twelve and "if American determines".**
- ✅ "Listen to the first words again: if American determines. Not a judge, and not an arbitrator. American." This is the reveal the whole video should be built to deliver.
- ⚠ It arrives without having been promised.

**P24 (6:56): Vroom revoked at Heathrow, July 2008.**
- ⚠ Time runs backwards (before Rothstein's December 2008 open) with no signal; it is an "and also" beat.
- ✂ Move it before P16 as the warning shot.

**P25–P26 (7:14–7:47): the lawsuit.**
- ⚠ No suspense: we have known since 0:40 that he loses.
- The one dramatic courtroom element, **a sales agent had told Rothstein what counted as fraud, and the judge ruled the written contract was the whole deal**, is buried in a subordinate clause ("whatever a sales agent had once told Rothstein…").
- That is the set piece: the promise a person made against the promise on paper. Stage it.
- ✅ "The paper won." Good.

**P27 (7:47): bankruptcy and "the record I've seen doesn't say".**
- ⚠ Deflation at 8:00. The honesty clause is right, but it should be a single clause inside a forward-moving sentence, not the end of a paragraph that stops the story.

**P28–P30 (8:00–8:58): AAdvantage, the other promise.**
- ✅ The payoff loop, and an original angle.
- ⚠ Told as a contract comparison, so it is abstract.
- ✅ "One of those promises ended up in a federal courtroom. The other ended up as collateral" is a fine line.
- **Missed:** a visual twin. The house plan has a second scale (S9); write *to* it ("same airline, same year, two scales").

**P31 (8:58): "The price is what you pay up front. The value is whatever the way out allows."**
- ⚠ A moral, which the house craft bans ("No recap, no moral"). It is a good aphorism; consider moving it into the AAdvantage turn as the reframing, and ending on image instead.

**P32 (9:15): ending.**
- ✅ "That one doesn't need a letter." A resonant last line and a true callback.
- ⚠ There is no forward hook to a next episode or series.

**What ep02 never does:**
- states the protagonist's *want* in a way that makes us root for or against him;
- has a scene with two people in it;
- dramatises a decision.

The arc of the story is "a contract was enforced". The arc of a great version is "a man who beat an airline at its own game meets the one clause he never read" (Harmon: need, go, search, find, take, return, change). That arc is a matter of sequencing and emphasis; the facts are the same.

### 2.3 The pipeline script (`how_cash_payers_fund_card_rewards/final.txt`), paragraph by paragraph

**P01 (0:00): "The seat folds flat. There is a duvet on it…"**
- ⚠ A lifestyle B-roll open with no person, no clock and no conflict.
- "The usual story says…" is a good instinct (the saturated frame named), but it takes 60 words to reach "Ninety-six percent", and 96% is a number without a body.

**P02 (0:35):**
- ⚠ "For every hundred points Amex hands out, it plans for ninety-six to come back. The other four, it expects, never will." The video's entire payoff in its second paragraph.
- "The answer starts on page after page of an accounting note" is a promise of tedium.

**P03 (1:05): number fog.** $16.5B liability, two "dials", "ultimate redemption rate", "weighted average cost per point" and "breakage" in one paragraph, with no person in sight. The predicted cliff.

**P04 (1:56): "None of this makes the grocery-line story wrong… Call that leg one…"** ⚠ The script argues with itself and labels its own structure ("leg one", "a second leg"); that is outline language left in the prose.

**P05 (2:25): "If there is a rewards card in your wallet… Keep that card in mind."** ⚠ An empty loop: it asks the viewer to hold something without telling them why. "The arrows on the diagram all point toward you" is a good visual instinct.

**P06–P08 (2:48–4:20): Dimon.**
- ⚠ "Watch one sweat", but nothing in the record shows sweat. Dimon is a spokesman for a quarter's accounting, not a protagonist; he wants nothing and risks nothing in this story (exactly what the protagonist gate now rejects).
- Three paragraphs verify a transcript ("A transcript from a third party is secondhand, so it is worth checking the bank's own paper") **aloud, as narration**. That is the fact gate's job leaking into the VO.

**P09 (4:20): "Now sit in Dimon's chair."** ⚠ The template move (see ep01). The seat is not a decision the viewer cares about.

**P10–P11 (4:45–5:53): back to 96%.** ⚠ The reveal was given at 0:35, so this is a recap. Then **"One honest caveat belongs here … The four percent is my own arithmetic … A forecast is a softer thing than a forfeit"** confesses the premise away at the midpoint.

**P12 (5:53): devaluation.** ✅ "It is inflation, in a currency with one central bank and no voters" is a good line, and a reused idea (ep01).

**P13 (6:38): "That answers the question from the start."** ⚠ The answer is announced; the central question closes at 6:38 of 9:20, and nothing replaces it.

**P14–P15 (6:57–8:20): CFPB complaints.** ⚠ A laundry list ("promotional conditions… devaluation… trouble redeeming… revocation… doom loop… claw-back… a system update"), with one anonymous consumer. The single person in the script appears at 7:00, unnamed, for one sentence.

**P16 (8:20): "Fairness to the evidence matters here… The sliver is small."** ⚠ The third hedge. The script ends by telling the viewer its thesis is minor.

**P17 (8:53): ending.** It restates the question ("Banks budget for rewards that will never be paid because…") and calls back to the seat.

**Diagnosis.** This is an essay that answers a question nobody in it is asking. Its defects are:
- no protagonist;
- the reveal spent in paragraph two;
- three honesty paragraphs (the rule "keep ONE honesty clause" was applied three times);
- lists instead of scenes;
- verification narrated aloud;
- a thesis the script itself calls small.

The angle gate and coverage gate added since would have stopped it earlier. Nothing in the pipeline would have made it *good*.

### 2.4 ep01 v3, briefly

ep01 v3 is the strongest structure we have, because it has:
- a clock ("forty million dollars a day… twenty-eight thousand dollars a minute, including the minutes he spent asleep");
- a protagonist with a deadline (Kirby, day 23);
- a heist frame ("built like a vault", "the tripwire", "Almost everything.").

"Almost everything." is a model rehook, and "Nimbly is doing a lot of work in that sentence" is the voice at its best.

Weaknesses:
- the Goldman's-chair template beat;
- Kirby disappears from the middle third;
- it ends on an aphorism plus a callback, like the others.

### 2.5 Why the scripts come out like this (root causes in the machinery)

1. **The rules are mostly negative.** EAR_RULES and `house_craft.yaml` say what *not* to do: no fog, no cliché, ≤3 date openers, ≤1 contrastive negation. A model obeying prohibitions writes the most probable compliant script, which is the average one. `lab.py`'s own docstring says exactly this ("a model asked for a script under a long list of rules writes the most probable script that obeys them, which is the average one"). The default pipeline ignores it.
2. **The beat sheet is a fact sequencer.** `BeatSheet` has `purpose`, `facts` and `spine_state` per paragraph, plus a question ladder as free text. It has no fields for:
   - the protagonist's want or pressure;
   - a scene's location, time or participants;
   - value shift;
   - loop open/close;
   - the plant for each payoff;
   - the link type (but/therefore).

   It is also generated with `effort="low"`.
3. **One-shot whole drafts.** There is a single `draft.d1` call for ~1,450 words. Nothing generates alternatives at the moments that decide retention: the first 30 s, the open at 0:55–1:30 where the context dip happens, the midpoint, the ending.
4. **Revision is driven by judges' complaints relative to a generic script.** Those complaints are about sameness ("seen it"), which revision cannot fix.
5. **Research hunts for claims, not story material.** `ResearchPlan` asks for questions, URLs, FRED and EDGAR. Nothing asks for scenes, dialogue in the record, people's own words, dates and places of decisions, or absurd details. ep02's best material (Bag, the 93 cents, Crandall's quote) came from a human's curiosity, not from the plan.
6. **No memory across episodes.** Nothing stops the same moves recurring; the house craft *encourages* recurring moves.

### 2.6 Experiments run for this audit ($0.68, 135 calls; `costs.jsonl` in the session scratchpad)

**A. Judge sanity and calibration.**
- Setup: four non-Anthropic judges (`openai/gpt-6.2-sol`, `google/gemini-4-hydrogen`, `qwen/qwen4-max`, `moonshotai/kimi-k3.1-pro`), every pair in both orders, reasoning at low effort.
- Results:
  - rewrite > original 8/8;
  - original > generic opening 8/8;
  - original vs itself: 8/8 ties;
  - rewrite > a hype/cliché version 8/8;
  - rewrite > a flattened version 8/8.
- **The ordinal judgments are reliable on clear pairs.**
- **The absolute numbers are not.** "% watching at 30 s" for the same text ranged 42–97 across judges. Use ranks, never the judges' retention numbers.

**B. Writers.**
- Five frontier models wrote ep02's cold open from the same brief and facts: GPT-6.3 Astra, Claude Fable 5.2, Claude Opus 5.5, Qwen 4 Max and Kimi K3.1 Pro.
- **All five structured it the same way** (date, letter, price, "the usual telling…", loan, ¶12, AAdvantage, $10B) and **all five spent the angle in 90 s**. This reproduces the "creative homogeneity" finding (Wenger and Kenett; Jiang et al., "Artificial Hivemind").

**C. Round robin.**
- The five drafts plus my rewrite, every pair, both orders, own family excluded: 90 judgments, 43/45 order-consistent.
- Results:

  | Entry | Wins |
  |---|---|
  | Rewrite | 34/34 |
  | Fable 5.2 | 23/34 |
  | Opus 5.5 | 21/34 |
  | Qwen 4 Max | 6/26 |
  | Kimi K3.1 Pro | 5/26 |
  | GPT-6.3 Astra | 1/26 |

- Caveats:
  - one brief, small N;
  - the Anthropic entries could only be judged by non-Anthropic judges (correct), but Astra could not be judged by an OpenAI judge either;
  - the judging prompt rewarded unanswered questions.
- Still, it is consistent with the craft diagnosis: **the gap is architecture (reveal discipline), not raw model talent.** Astra is the best short-fiction model by benchmark, and wrote the flattest documentary open.

---

## 3. Part 2: craft research (with sources)

### 3.1 Hooks: the first 5, 15 and 30 seconds

- **YouTube's own definition.** "Intro" in the retention report is the share still watching at 30 s. Spikes are rewatched or shared moments; dips are skipped or abandoned ones ([YouTube Help: key moments for audience retention](https://support.google.com/youtube/answer/9314415)). Our hook target is a metric YouTube measures.
- **The first minute decides; then re-engage.** The leaked "How to Succeed in MrBeast Production" guide (authenticity unconfirmed) reportedly says:
  - the first minute is where the most viewers leave and must match the title and thumbnail;
  - minutes 1–3 move from "hype to action", using "wild progression" (cover ground fast);
  - minutes 3–6 carry "the most exciting and engaging content", with re-engagement around 3 and 6 minutes

  ([Tubefilter summary](https://www.tubefilter.com/2024/09/17/mrbeast-internal-production-guide-leaked-key-points/); [OMR, German](https://omr.com/de/daily/mrbeast-doc-pdf-leak); [Alexander Jarvis notes](https://www.alexanderjarvis.com/memo-how-to-succeed-in-mrbeast-production/); [Zack Chewning](https://zackchewning.substack.com/p/content-lessons-from-the-1-youtubers)). Our `reveal_cadence` already encodes 20 s / 30 s / 3 min / 6 min; the missing piece is *what fills them*.
- **The three-move hook (Kallaway, via secondary summaries).**
  1. Context lean-in (define the topic so it is interesting).
  2. A scroll-stop interjection ("but"…).
  3. A contrarian snapback (a turn that redirects while staying on topic).

  ([SozAI summary](https://sozai.app/transcript/create-irresistible-hooks-blow-content/); [WriteWithAI](https://writewithai.substack.com/p/this-youtube-hook-formula-generates)). The rewrite's "Every version of this story you've heard says American made a dumb mistake. It didn't." is exactly this.
- **The curiosity gap and ethical clickbait.**
  - Loewenstein's information-gap theory: curiosity arises from a *highlighted* gap between what we know and what we want to know ([CMU, Golman and Loewenstein](https://www.cmu.edu/dietrich/news/news-stories/2021/golman-click.html); [PMC review](https://pmc.ncbi.nlm.nih.gov/articles/PMC8799425)).
  - Veritasium's "Clickbait is Unreasonably Effective" separates legitimate bait (it pays the gap off) from clicktrap ([summary](https://sozai.app/transcript/clickbait-unreasonably-effective/); [Gigazine](https://gigazine.net/gsc_news/en/20210830-clickbait-effective)).
  - The rule for us: **highlight the gap explicitly, and pay it off on time.**
- **Our derived hook rules.**
  - 0–5 s: a moving image plus one dissonant detail ("he has no ticket").
  - ≤15 s: the click paid (the object or number promised).
  - ≤30 s: the central question with an edge.
  - ≤45 s: a stake for the viewer *and* a reason for the person who knows the story to stay.
  - The hook may *promise* the angle; it must not *explain* it (finding #8).

### 3.2 Loops, cadence and causality

- **"But" and "therefore", not "and then"** (Trey Parker and Matt Stone, NYU / mtvU *Stand In*): beats linked by causation are a story; beats linked by "and then" are not ([Cracked](https://cracked.com/article_43358_trey-parker-and-matt-stones-surprise-nyu-class-contains-some-great-writing-advice.html); [No Film School / Tony Zhou](https://nofilmschool.com/2015/04/tony-zhou-storytelling-video-essay-f-fake-therefore-but-and-then); [The Hustle](https://thehustle.co/the-storytelling-secrets-that-netted-matt-stone-and-trey-parker-600-million-dollars)). Paddy Galloway's panel with Colin and Samir has a chapter titled "Causation beats chronology in storytelling" ([transcript](https://thetranscriptdesk.substack.com/p/the-youtube-playbook-in-37-minutes)).
- **Ira Glass's two building blocks.**
  - The anecdote (a sequence of actions that feels like "a train with a destination") raises questions, constantly.
  - It is followed by a moment of reflection that says why it matters.
  - In other words: action, action, action, reflection ([Story Center](https://www.storycenter.org/storycenter-blog/blog/2013/7/1/ira-glass-on-storytelling); [Visakan](https://visakanv.com/archives/2013/03/19/building-blocks-of-storytelling-ira-glass)).
  - Our scripts invert this: reflection, reflection, one action.
- **Open and nested loops.** There is no reliable academic source for "a new question every N seconds". Practitioner consensus plus our own reveal cadence gives:
  - always ≥1 open question;
  - a new or raised question every 30–60 s;
  - micro-loops closed in 5–20 s;
  - sequence loops closed in 1–3 min;
  - one spine loop closed in the last 15%.

  Treat these as targets to calibrate against our own retention curves.
- **Suspense over surprise.** Hitchcock's bomb under the table: tell the audience about the bomb, and every innocent minute becomes tense ([No Film School](https://nofilmschool.com/alfred-hitchcock-and-francois-truffaut-explain-surprise-vs-suspense); [Bordwell's critique](https://davidbordwell.net/blog/2013/11/29/hitchcock-lessing-and-the-bomb-under-the-table/)). The house craft lists this rule, but no script uses it. Bag Rothstein and ¶12 are both bombs we revealed as surprises.

### 3.3 Structure

- **Harmon's Story Circle**: You → Need → Go → Search → Find → Take → Return → Change ([StudioBinder](https://studiobinder.com/blog/dan-harmon-story-circle); [Final Draft](https://www.finaldraft.com/blog/how-to-harness-dan-harmons-story-circle-to-tell-better-stories)). For business stories, map it onto the institution *and* a person: the airline needs cash (Need), sells forever (Go), the customers find the edge (Search/Find), the airline pays (Take), finds the clause (Return), and the promises are rewritten (Change).
- **McKee, value shifts.**
  - A scene must turn a value-charged condition from + to − or − to +; if it doesn't turn, it is activity, not story.
  - The turning point is the gap between expectation and result ([McKee, "Do your scenes turn?"](https://mckeestory.com/do-your-scenes-turn/); [Shortform summary](https://www.shortform.com/blog/robert-mckee-story-structure/)).
  - Encode it: every sequence has `value`, `charge_in`, `charge_out`; a sequence with in == out fails.
- **The midpoint as a false victory or false defeat** (Save the Cat): stakes rise either way ([Save the Cat](https://savethecat.com/about-the-beats/cracking-the-midpoint-the-false-victory)). ep02's midpoint ("it read the contract") is a false defeat for the airline that turns. Good. What's missing is a **false resolution** before the end: the viewer thinks the story is over at the ruling, *but*…

### 3.4 Character in business stories, and making mechanisms dramatic

- Give the institution a face from the documents: a signatory, an investigator, the judge, the salesman. Use quoted filing language as dialogue (already a house rule; underused).
- **Want, need and antagonist force** for each sequence: who wants what, and what stops them. A mechanism (a loan, adverse selection) becomes dramatic when it is *someone's problem with a deadline*. ep01's "forty million a day" turned a financing structure into a heist with a clock.
- **Dramatising abstractions.**
  - Follow one unit (one swipe, one seat, one dollar) through the system; ep01 does this.
  - Personify the counterparty ("you're the lender").
  - Give the money a direction on the spine.
  - Convert every headline number into a body (time, distance, a person's salary).

### 3.5 Specificity, showing the document, voice, and writing for the ear

- **Specificity.** The odd exact detail (93 cents) carries truth and humour at once. It is our strongest current skill; we should *mine for it* in research (§4.2).
- **Show the document.** It is our moat: slop channels don't read the documents. But a document reveal needs a *plant* and a *reading*: highlight, read slowly, then translate.
- **Writing for the ear** (NPR Training):
  - say the line aloud before writing it;
  - conversational phrasing;
  - fragments are fine;
  - shorter and simpler than print

  ([NPR Training: print to radio](https://www.npr.org/sections/npr-training/2025/05/30/g-s1-65814/the-journey-from-print-to-radio-storytelling-a-guide-for-navigating-a-new-landscape); ["Would you say it that way?"](https://www.npr.org/sections/npr-training/2025/05/31/g-s1-66074/would-you-say-it-that-way-tips-on-writing-for-your-voice)). Broadcast guides also warn against stacking numbers ([Human Kinetics](https://us.humankinetics.com/blogs/excerpt/tips-for-writing-for-broadcast)). Our lint covers rhythm; add **breath and stress marks** for TTS (§4.9).
- **Voice, humour and the persona.**
  - Parasocial bonds with YouTubers are measurably emotionally fulfilling ([Scientific Reports 2024](https://link.springer.com/10.1038/s41598-024-58069-9)), and parasocial connection predicts trust in the information ([Quarterly Journal of Marketing 2025](https://www.jstage.jst.go.jp/article/marketing/45/3/45_2025.032/_html/-char/en)).
  - Evidence for faceless voice-only channels is thin; I found no study.
  - Practical consequence: the narrator needs *recurring, recognisable judgments and running jokes*, not recurring sentence templates. Recurring persona traits build attachment; recurring phrasings read as a machine.
  - YouTube's 2026 finance-persona policy (house craft §5) means the persona is a storyteller with taste, never an advisor.

### 3.6 Endings and series hooks

- Answer the central question in one line, then the final turn: reframe the opening image. ep02's last line does this well.
- Add a **series hook**: one unanswered question that the *next* episode owns, set up in the last 20 s. None of our scripts has one.

### 3.7 Open resources

| Resource | What | Use for us | Caveat |
|---|---|---|---|
| [EQ-Bench Creative Writing v3](https://github.com/EQ-bench/creative-writing-bench) | 32 prompts × 3 iterations; rubric plus pairwise Glicko-2 Elo; judge Claude Sonnet 4.6; length/position/verbosity mitigations | Model ranking; its bias controls are a template for ours | eqbench.com was blocked for us. Aggregators (Dec 2026) put GPT-6 Astra about 2175, Kimi K3.1 Pro about 2170 and Claude Fable 5.1 about 2151 at the top ([benchleader](https://www.benchleader.com/benchmarks/eqbench_creative_writing), [llm-stats](https://llm-stats.com/benchmarks/creative-writing-v3)). Surge argues EQ-Bench rewards overwriting ([Hemingway-bench](https://surgehq.ai/blog/hemingway-bench-ai-writing-leaderboard)). |
| [Lech Mazur LLM Creative Story-Writing Benchmark](https://github.com/lechmazur/writing) (read directly; updated Dec 14, 2026) | 69 writers; 141k pairwise judgments, both orders, multiple evaluator families, Thurstone with order correction, bootstrap CIs | **The best current evidence on writer quality.** Top: GPT-6.3 Astra 4.26, GPT-6.2 Astra 4.23, Claude Fable 5.2 3.49, Qwen 4 Max 3.46, Fable 5.1 3.45, Opus 5 3.39, Opus 5.5 3.27, …, Kimi K3.1 Pro 2.30 (#12). Gemini 3.1 Pro Preview, our current judge, is #60 as a *writer*. | Short fiction (600–800 words) with required elements, not documentary narration; our own test disagreed on Astra |
| [Hemingway-bench (Surge)](https://surgehq.ai/blog/hemingway-bench-ai-writing-leaderboard) | Human expert writers as judges | A reminder that human taste and LLM judges diverge | Snapshot rankings are older |
| [LitBench](https://arxiv.org/abs/2507.00769) (EACL 2026) | 2,480 debiased human-labelled story pairs plus a 43,827-pair training set (r/WritingPrompts) | **Judge calibration and reward-model training.** The best zero-shot judge was 73% agreement; trained Bradley-Terry and generative reward models reached 78%; **distilled chain-of-thought hurt** | Fiction, Reddit taste |
| [Tell Me A Story / Agents' Room](https://arxiv.org/abs/2410.02603) (DeepMind, ICLR 2025) | About 350 expert-written stories (~2,000 words) from workshops; a multi-agent planning/writing framework | Gold "known-great" long-form passages for judge calibration; the planner/writer split mirrors our spec | Own licence terms |
| [LAMP corpus](https://arxiv.org/abs/2409.14509) (Chakrabarty et al., CHI 2025) | 1,057 LLM paragraphs edited by professional writers (8,035 edits) in a 7-category idiosyncrasy taxonomy (clichés, unnecessary exposition…) | A trained editor pass and "AI-tell" detector; the before/after pairs are perfect calibration items | Check the licence |
| [Antislop sampler / slop-score](https://github.com/sam-paech/antislop-sampler) ([slop-score](https://github.com/sam-paech/slop-score), MIT lists; [ICLR 2026 paper](https://arxiv.org/abs/2510.15061)) | Over-represented phrase lists, "not X but Y" detection, n-gram forensics | Upgrade our `banned_phrases` with measured lists, and run [slop-forensics](https://github.com/sam-paech/slop-forensics) over *our own* corpus to find house tics | — |
| [Verbalized Sampling](https://arxiv.org/abs/2510.01171) (ICML 2026) | Ask for N responses *with probabilities*; 1.6–2.1× diversity in creative writing; +25.7% human ratings | Candidate generation for hooks, set pieces and endings | — |
| [Dramatron](https://arxiv.org/abs/2209.14958) (DeepMind) | Hierarchical: logline → title → characters → beats → locations → dialogue; tested with 15 industry professionals | The shape of our "story spine" stage | Designed for co-writing, not autonomy |
| [Re3](https://arxiv.org/abs/2210.06774) / [DOC](https://aclanthology.org/2023.acl-long.190) (Yang, Klein et al.) | Plan → draft → rewrite → edit; a detailed outline plus a controller; DOC +22.5% coherence, +20.7% interestingness vs Re3 | Section-by-section drafting against a detailed outline, not one-shot | Older models |
| [STORM](https://arxiv.org/abs/2402.14207) (Stanford, NAACL 2024) | Perspective-guided question asking with simulated expert conversations, then an outline | Research stage: perspectives (the litigant, the airline analyst, the points hobbyist, the regulator) generate *story* questions | Wikipedia-style output |
| [PleIAs/YouTube-Commons](https://huggingface.co/datasets/PleIAs/YouTube-Commons) | 22.7M CC-BY YouTube transcripts | Could mine structures of top documentary transcripts | **These are YouTube transcripts, and this project forbids YouTube transcript downloads. Owner decision; I recommend not using it.** No dataset pairs scripts with retention. |

**Research on judges**
- LLM judges **fail to correlate with expert writers** on creativity ([Art or Artifice, CHI 2024](https://arxiv.org/abs/2309.14556): none of the LLM assessors positively correlated with experts on the TTCW).
- Position bias varies by judge *and* task ([Judging the Judges](https://arxiv.org/abs/2406.07791)).
- Self-preference exists, though much of it may be evaluator uncertainty (search summaries of 2026 work).
- LLM outputs are homogeneous across vendors ([Wenger and Kenett](https://arxiv.org/abs/2501.19361); [Do LLMs always tell the same stories?](https://arxiv.org/pdf/2606.17350)).
- Conclusion: **use judges for pairwise ranking on calibrated criteria, verify each judge on a gold set, exclude the author's family, never use absolute scores, and put a human in the loop on the decisions that matter** (the hook and the final).

---

## 4. Part 3: the spec, "Story Engine v4"

Design principles:
- **One author, rich architecture, tournaments only where retention is decided, judges you can trust, hard checks in code.**
- It replaces `author.py`'s draft/AB/revise core and absorbs `writing/lab.py`'s tournaments.
- It keeps the angle stage, research (extended), fact gate, ledger, checkpoints and status semantics.

### 4.1 The stages and artifacts

```
S0 PACKAGE+PREMISE   title/thumbnail pairs (existing angle stage) + a one-sentence PROMISE + the saturated frame to beat
S1 RESEARCH+         facts.json (existing) + story_material.json (scenes, people, quotes-in-record, absurd details, documents)
S2 STORY ARCHITECT   story_spine.json  (logline, dramatic question, Story Circle map, sequences with value shifts)
                     characters.json   (protagonist want/need/pressure/flaw/interiority lines; antagonist + best argument;
                                        supporting cast by function; the viewer's seat)
                     reveal_schedule.json (every reveal: plant time, payoff time, surprise vs suspense)
                     curiosity_map.json (loop ledger: id, viewer's phrasing, open_s, raise_s[], close_s, parent, type)
                     causality_chain.json (beat → link BUT|THEREFORE → beat)
                     set_pieces.json   (3–5 staged scenes: where, when, who, object/document, turn, visual)
                     visual_plan.json  (spine states S1..Sn bound to beats; metaphor and gag list; ironic cutaways)
                     retention_map.json (predicted drop points and the rehook planned at each)
     ⟲ ARCHITECT TOURNAMENT: 3 competing spines (different protagonists/entry points) → pairwise → winner (+ owner pick)
S3 MOMENT TOURNAMENTS  hooks (24) → cold opens (6) → winner;  set pieces (3 each);  midpoint turn (4);  ending + series hook (8)
S4 SEQUENCE DRAFTING  sequence by sequence against the spine and ledger, 2 variants per sequence, panel picks; stitched
S5 TABLE READ        6 personas × 3 model families read in 15-second windows → attention curve, exits with codes, loop recall
     ⟲ WINDOW REPAIR: worst 5 windows × 3 rewrites → pairwise → keep only if the window and its neighbours improve
S6 PUNCH-UP          targeted diff passes: specificity, humour (joke list), VO rhythm/breath, buttons, callbacks, AI-tells (LAMP taxonomy)
S7 HARD GATES (code) loop ledger, causality, specificity floor, number fog, protagonist presence, visual coverage,
                     template-tic distance from past episodes, plant-before-payoff, runtime, existing lint
S8 FINAL JUDGING     blind pairwise vs CURRENT CHAMPION script(s) and vs GOLD set anchors, calibrated judge ensemble;
                     owner listens to the first 90 s of the top 2 (TTS) and picks
S9 FACT GATE         existing studio/factcheck + "story-safe fixer" (a fix must preserve the beat's function and loop events)
S10 DIRECTED SCRIPT  per-line JSON → editor/renderer (VO, display, beat, loops, spine transition, engine, on-screen text,
                     SFX/music, delivery marks) + a human-readable shooting script
```

### 4.2 S1 Research+: hunt for story material, not only facts

Add a `StoryMaterial` schema next to `FactBase`, with each item tied to a fact id:

| Item | Fields |
|---|---|
| `scenes` | `when`, `where`, `who`, `what_happened`, `source` |
| `voices` | people's own words in the record (court testimony, interviews, filings), status-labelled |
| `details` | odd exact specifics, e.g. "$233,509.93", "Bag Rothstein", "3,009 / 2,523" |
| `documents` | the actual line to show and highlight |
| `faces` | named people on every side: the investigator, the judge, the salesman |
| `ironies` | — |
| `clocks` | deadlines and rates of loss |

Method:
- STORM-style perspective questioning: simulate 4 perspectives (the protagonist's lawyer, the company's analyst, a hobbyist who knows the product cold, a regulator) and let each ask the research model questions.
- A mandatory question per topic: **"What is the single strangest true detail in the record?"**
- Run it on cheap models: `openai/gpt-6.1-terra` or the existing research role with search. Cost about $0.15.

### 4.3 S2 The story architect (the missing stage)

**Writer: the lead author model** (Fable 5.2, Opus 5.5 as fallback), effort high, run 3 times with different *entry-point constraints*:
- open on the protagonist;
- open on the antagonist or investigator;
- open on the document.

It emits all the S2 artifacts as structured JSON. The core prompt, abridged:

```
You are the story architect for Line Item. You do not write narration. You design a story a viewer cannot leave.
Inputs: PROMISE, SATURATED FRAME (what everyone already says), FACTS (ids), STORY MATERIAL (scenes, voices, details).
1. Logline in one sentence with a protagonist, a want, an obstacle and a cost.
2. Dramatic question the whole video answers (closed in the last 15%).
3. Characters: protagonist {want, need, pressure, flaw, two interiority lines from the record}; antagonist force
   {face from the documents, its BEST argument}; 2–4 supporting by function; the viewer's seat (a decision we put them in).
4. Sequences (5–7, 60–150 s each): Story Circle step, value at stake, charge in → charge out (must differ),
   link to previous (BUT or THEREFORE only), the set piece if any, the spine state.
5. Reveal schedule: for every reveal, plant time and payoff time. Prefer suspense (plant early) for the two biggest.
6. Curiosity map: every question the viewer will hold, phrased as they would, with open/raise/close seconds; never
   a 20 s window with nothing open; a new or raised question every 30–60 s; the central question NOT answered in the open.
7. Retention map: name the predicted drop points (0:30, ~0:55 context dip, ~3:00, ~6:00, pre-ending) and the rehook at each.
8. What the viewer must NOT learn before minute N (the info-dump guard).
Use only fact ids; invent nothing. Return JSON matching the schema.
```

Then a **spine tournament**: 3 candidates, compared pairwise by the calibrated judge ensemble on a *spine rubric* (curiosity, character, escalation, originality vs past episodes). The owner sees the top 2 loglines plus sequence lists and can override. This is the single highest-leverage human touchpoint: 2 minutes of the owner's time.

### 4.4 S3 Moment tournaments (generate many, select well)

| Moment | Generate | Lenses / method | Select |
|---|---|---|---|
| Hook (first 15–20 s) | 24 | 8 lenses from `lab.OPEN_LENSES` × 3 writer families (lead author, Qwen 4 Max, Kimi K3.1 Pro), using **Verbalized Sampling** ("give 8 hooks with the probability you'd write each; include low-probability ones") | Swiss pairwise, 4 rounds, then Bradley-Terry; top 6 |
| Cold open (0–90 s) | 6 (top hooks expanded by the lead author, against the curiosity map) | Must open ≥4 loops and close ≤1; must not reveal anything the reveal schedule holds back | Full round robin, both orders, 4 judges, then the owner listens to the top 2 via TTS |
| Set pieces | 3 per set piece | Scene-led / document-led / second-person | Pairwise, 3 judges |
| Midpoint turn | 4 | False victory / false defeat / reframe / reveal | Pairwise |
| Ending and series hook | 8 | Callback-reframe / last document / quiet line / question for next episode | Pairwise, plus a check that it doesn't reuse the last 5 endings |

Tournament mechanics:
- Pairwise only, both orders.
- Judges ≥3 families, excluding the author's family *for that candidate*.
- Ties allowed. Bradley-Terry with judge reliability weights (§4.7).
- Stop early when the top candidate's lower bound beats #2's upper bound.

### 4.5 S4 Sequence drafting

- The lead author writes each sequence (5–7) **in order**, with:
  - the full spine, ledger and characters in context (prompt-cached);
  - the previous sequences' final text;
  - the *next* sequence's opening loop (so every sequence ends pulling forward).
- Two variants per sequence: the lead author at two temperatures/lenses, or lead plus Qwen 4 Max. The panel picks.
- Each sequence returns its text plus **self-annotated events**: loops opened, raised and closed; link type; value shift; spine transitions; facts used. S7's code checks these annotations against the text.
- No sequence may contain a numbered list, more than one honesty clause per script, or verification narrated aloud ("a transcript from a third party is secondhand…").

### 4.6 Models (evidence as of Dec 18, 2026; OpenRouter `/api/v1/models`, prices per M tokens in/out)

| Role | Pick | Why | Price |
|---|---|---|---|
| Lead author (architect, drafting, punch-up) | `anthropic/claude-fable-5.2`; fallback `anthropic/claude-opus-5.5` | #3 on Lech Mazur's pairwise fiction benchmark (3.49) and won our documentary cold-open round robin among models (23/34). Opus 5.5 is #7 (3.27) and 21/34 in our test, at half the price. Note: Fable 5.2 refused 58/400 fiction prompts on the benchmark; keep the fallback wired. | $8/$40; Opus $4/$20 |
| Diversity writers (hooks, variants) | `qwen/qwen4-max`, `moonshotai/kimi-k3.1-pro` | Qwen 4 Max is #4 on Lech Mazur (3.46) at a fifth of Fable's price. Kimi K3.1 Pro is near the top of EQ-Bench CW v3 per aggregators (about 2170) and #12 on Lech Mazur. Both lost our cold-open test, but they are for *candidate diversity*, not final prose. | $1.42/$4.27; $0.21/$8.10 |
| Not recommended as lead (yet) | `openai/gpt-6.3-astra` | #1 on Lech Mazur (4.26) but last in our task test (1/26). Re-test on 3 briefs before ruling it in or out; it may be strong at set-piece prose. | $8/$40 |
| Judges (pairwise ensemble) | `openai/gpt-6.2-sol`, `google/gemini-4-hydrogen`, `qwen/qwen4-max`, `moonshotai/kimi-k3.1-pro` (+ `anthropic/claude-sonnet-5.5` when no Anthropic text is in the pair) | 100% correct on our anchors, 43/45 order-consistent, cheap (about $0.004 per pairwise call). **Replace the stale defaults** (`openai/gpt-5.5`, `google/gemini-3.1-pro-preview`, `x-ai/grok-4.7`, `qwen/qwen3.8-max-0902`); Gemini 3.1 Pro Preview is #60 and Grok 4.7 #32 as writers, and both are superseded. | $2/$10; $1.5/$7.5; … |
| Table-read panel | `deepseek/deepseek-v4.1-flash-1214`, `google/gemini-4-hydrogen`, `openai/gpt-6.1-terra`, `anthropic/claude-haiku-5.5` | Cheap and multi-family; personas spread across families | ≤$1.5/$7.5 |
| Research / extract / verify | Keep existing roles; upgrade `research` to `openai/gpt-6.1-terra` (cheaper, newer) after a replay test | — | — |

Rule: re-run the model check quarterly with the S8 gold set. A leaderboard is a prior; our gold set decides.

### 4.7 Trustworthy judging

1. **Pairwise only, both orders, ties allowed.** No absolute scores and no retention percentages. Our test: judges' 30-second retention numbers for one text ranged 42–97.
2. **Family exclusion per pair**, not per run: a judge never sees its own family's text.
3. **Low reasoning effort and a short rationale *after* the pick.** LitBench found that distilled chain-of-thought *hurt* creative-writing verification.
4. **The gold set** (`studio/script_engine/gold/`), ~60 pairs in five classes:
   - **a. Degraded twins (code-generated)** from strong passages, one per failure mode: flattened (de-specified), hype/cliché, info-dump (angle front-loaded), spoiled loop (question answered at once), number fog, protagonist removed, template tics inserted, "and then" chronology. A judge must pick the original. These test *sensitivity to our specific failures*; our hype and flat twins passed 8/8, so the subtler twins are the real test.
   - **b. Owner-labelled pairs.** The owner blind-picks 30 pairs from our drafts and alternatives (about 20 minutes). This is the house-taste anchor.
   - **c. Published-retention pairs** (once videos are live): passages from our own videos where relative retention held vs dropped (YouTube Studio key moments). This is the only ground truth for "holds attention".
   - **d. External anchors.** LAMP before/after (professionally edited vs raw LLM) and Tell Me A Story excerpts vs model rewrites.
   - **e. Known-great documentary prose we are licensed to use.** Write-ups by the owner, or public-domain or open-licence narration. *Not* downloaded YouTube transcripts.
5. **Judge qualification and weighting.** Each judge's accuracy on the gold set and its order-consistency are measured on every model change. A judge below 80% gold accuracy or 85% order-consistency is dropped. The rest are weighted by log-odds of gold accuracy in the Bradley-Terry fit.
6. **Separate critics from preference judges.**
   - Critics find flaws with line references (an adversarial "where do you leave and why", with house exit codes).
   - Preference judges only pick.
   - Critics feed repair; judges decide.
7. **The human at the two decisions that matter**: the spine pick (S2) and the cold-open pick (S3). Each takes the owner under 5 minutes, through a TTS preview.
8. **Later:** train a small Bradley-Terry reward model on accumulated pairs (owner picks plus retention pairs plus judge consensus) once there are 500 or more. LitBench's trained reward models beat the best zero-shot judge, 78% vs 73%.

### 4.8 Hard checks in code (S7)

All of these run on the sequence annotations plus the text, with no model call. Each fails with a line reference.

| Check | Rule (initial thresholds; calibrate on retention data) |
|---|---|
| **Loop ledger** | Every opened loop closes. Never more than 20 s (about 52 words) with zero open loops. A new or raised loop at least every 60 s. The central loop is not closed before 85% of runtime. No loop closed within 10 s of opening unless marked `micro`. At most 4 open at once (the cognitive cap), replacing `open_loops_max: 2`. Payoff loops may run long if re-armed every ≤180 s (replaces the ep02 `payoff_loop_exempt` request). |
| **Causality chain** | Each sequence and beat link is BUT or THEREFORE; at most one MEANWHILE. A paragraph-opener classifier (regex plus a list: "Then", "Next", "In 19xx", "By 19xx", "Later") flags chronology links; ≤10% of paragraphs. |
| **Plant before payoff** | Every reveal in `reveal_schedule` with `type: suspense` has its plant present in the text before the payoff, and the plant contains the reveal's anchor term (e.g. "Bag"). Every proper noun first mentioned after 50% of runtime and used in a reveal must have been planted. |
| **Specific-detail density** | Per 100 words: (proper nouns + numbers-with-units + dates + quoted words + concrete-object nouns from a lexicon) ≥ 6; abstraction ratio (lexicon: system, mechanism, value, promise, structure, process, model…) ≤ 3 per 100 words; no 150-word window under 3. Calibrate on ep01/ep02 paragraphs the judges loved vs flagged. |
| **Number fog** | ≤3 spoken figures in any rolling 52-word (20 s) window; ≤1 per sentence unless it is a comparison pair; every "headline" figure (the first use of a figure ≥ 1M, or one flagged by the beat) is followed within 2 sentences by a conversion (per day, per person, a distance, against something known). |
| **Protagonist presence** | The protagonist (name or unambiguous pronoun) appears in every 90 s window, except one declared "away" sequence of ≤120 s. Every act has a named person. |
| **Scene ratio** | ≥30% of runtime in scene mode (set-piece annotated paragraphs with when/where/who); ≤90 s consecutive pure exposition. |
| **Honesty-clause budget** | Exactly 1–2 per script; never a whole paragraph; never at a sequence end in the last 20% (deflation). |
| **Narrated-verification ban** | Regex for "third-party transcript", "secondhand", "worth checking", "the filing says … paraphrased". Verification lives on screen (source tags), not in the VO. |
| **Template distance** | Over the last 5 episodes' finals: no shared 5-gram outside quotes and names, and signature-move blacklist hits = 0 ("sit in X's chair", "If you have miles/a card", "the record I've seen doesn't say", "central bank"). Structure fingerprint (open type, midpoint type, ending type, stake device) must differ from the previous episode in ≥2 of 4. Run slop-forensics over our corpus monthly to refresh the list. |
| **Visual coverage** | Every sentence has a `visual.engine`; no more than 8 s without a visual change; every spoken number has `on_screen`; every quoted document line has a `doc_quote` with source; each spine state change is bound to a word. |
| **Existing lint** | Rhythm, banned phrases and patterns, date openers, digits in VO (keep). Align WPM: the house YAML says 160; `author.py` and `lab.py` say 155. |
| **Runtime** | Flagship 10–16 min (the house YAML) vs the pipeline's 1,350–1,550 words (≈9–10 min): pick one; the YAML says flagships should be 10+. |

### 4.9 S10 The directed script (what the edit receives)

One JSON object per sentence. Markdown is a rendering of it; `ep02_rewrite_first90s.md` §3 shows the table view.

```json
{
  "id": "P05.s2", "t_start": 55.2, "t_end": 59.8,
  "vo": "And the airline's case against him will come down to a passenger named Bag Rothstein.",
  "display": "…a passenger named Bag Rothstein.",
  "beat": "B03", "sequence": "Q1-cold-open", "link": "THEREFORE",
  "loops": [{"op": "open", "id": "L4", "q": "Who is Bag Rothstein?"}],
  "facts": ["F27"],
  "visual": {"engine": "DOC", "what": "booking record mock-up; second line ROTHSTEIN/BAG blinks",
             "spine": null, "on_screen": ["ROTHSTEIN/BAG"], "cutaway": null},
  "audio": {"music": "cue-1 sparse", "sfx": ["keyboard tick"], "duck": true},
  "delivery": {"pace": "slow", "stress": ["Bag"], "pause_after_s": 0.4}
}
```

- Spine changes are explicit (`"spine": {"from": "S6", "to": "S7", "on_word": "contract", "action": "tilt to latch ¶12"}`), so the renderer's `SpineDiagram` state table is driven by the script, not by a hand-written `beats.md`.
- Delivery marks feed TTS: SSML-like breaks and emphasis.
- This merges two existing artifacts: `DirectedScript` (v1, used by `make`) and `final.txt` plus `final_display.txt` (v3). There should be one.

### 4.10 S5 The table read (simulated audience, second-by-second)

- **Personas.** House personas (Dana, Marcus, Priya, Tom, Jess, Luis) are each instantiated on 3 families: 18 readers.
- **Input.** The script in 15-second windows (about 39 words), revealed **one window at a time**, so a reader cannot look ahead. Each reader carries its state forward in the same conversation.
- **Per window, each reader returns** (strict JSON):
  - `p_continue` (an ordinal 1–5, not a percent);
  - `open_questions` (in their words);
  - `confusion` (bool, with the phrase);
  - `exit_code` (house codes, or none);
  - `best_line`.
- **Aggregation.** The predicted attention curve is the product of the per-window continue probabilities. The 1–5 values are mapped to probabilities by an isotonic fit against **our real retention curves** once there are 3 or more videos; until then, read it ordinally only.
- **Loop-recall probe.** At 3:00, 6:00 and the end, ask each reader "what are you waiting to find out?" Compare the answers with the curiosity map. If readers can't name the central question, the loop isn't landing, whatever the ledger says.
- **Output** (`table_read.json`):
  - the 5 worst windows, with exit codes, which go to window repair;
  - the 5 best lines, which are protected from edits.
- **Cost.** 18 readers × ~40 windows, with cached context and sequential turns, is about 720 short turns on cheap models. About $0.40 per read; 2 reads per script.

### 4.11 Cost per script (estimate; prompt caching on for Anthropic and OpenAI where available)

| Stage | Est. USD |
|---|---|
| S0–S1 angle plus research plus story material | 0.75 |
| S2 architect × 3 (Fable, high) plus spine tournament | 1.10 |
| S3 hooks (24) and opens (6), set pieces, midpoint and endings, plus tournaments (~200 cheap pairwise calls) | 1.60 |
| S4 sequence drafting, 6 × 2 variants plus panel picks | 1.20 |
| S5 table read × 2 plus window repair (5 × 3 plus judging) | 1.30 |
| S6 punch-up passes × 4 (diff edits) | 0.70 |
| S8 final judging vs champion and gold (whole-script pairs, 4 judges × 2 orders) | 0.40 |
| S9 fact gate (existing) | 0.70 |
| S10 directed script and visual pass | 0.35 |
| **Total, flagship** | **about $8 (range $6–11)** |
| Lean mode (Opus 5.5 lead, 12 hooks, 1 table read, 1 spine) | about $3.5 |

Today's pipeline is capped at $3 and its live run spent $1.27. Spending $8 to move a script from 6 to 8.5 is the cheapest quality lever in the whole platform, because the voice, edit and render all inherit the script.

### 4.12 Build order (buildable in about 2–3 weeks of focused work)

1. **Week 1: architecture and gates.**
   - `StoryMaterial` research.
   - S2 architect schemas and prompt.
   - Code checks: loop ledger, causality, plant/payoff, number fog, presence, template distance.
   - The directed-script schema.
   - Wire `make.py` to this path; retire `agents/creative.py` drafting and `engine.py`'s committee into one module, or delete them.
2. **Week 2: tournaments and judging.**
   - Port `lab.py`'s open tournament with Verbalized Sampling.
   - Pairwise Bradley-Terry with judge weights.
   - Gold set v1 (degraded twins in code plus 30 owner-labelled pairs).
   - Judge qualification.
   - Replace the generic-baseline gate with champion plus gold.
3. **Week 3: table read and repair.**
   - Windowed readers, loop-recall probes, window repair.
   - TTS preview of the top 2 opens for the owner.
   - Then re-run ep02's topic and the cash-payer topic end to end and blind-test against `ep02/final.txt`.
   - **Acceptance:** the new pipeline's script beats ep02 final ≥6/8 with qualified judges, *and* the owner prefers it blind.

---

## 5. Code review of the script systems (efficiency and consolidation)

1. **Consolidate four systems into one.**
   - `studio.make` → `writers_room` → `agents/creative.py` or `writing/lab.py` is the path that produces the `DirectedScript` the backend consumes.
   - `script_engine` (documented as the default) produces `final.txt`, which nothing downstream reads.
   - `engine.py` (the committee, about 1,200 lines) is dead weight behind `--committee`.
   - Recommendation: a single `studio/story/` package with v4 stages. Keep `factcheck/`, `runtime.py` (ledger, checkpoints, roles) and `craft` lint. Port `lab.py`'s tournaments and liveliness. Delete `engine.py`'s committee and the `creative.draft` and `pick_best` paths once v4 passes acceptance. Tests: `test_script_pipeline.py` (40), `test_script_engine.py` (16), `test_script_lab.py` (9) and `test_writers_room.py` (7) collapse accordingly.
2. **Stale and contradictory config.**
   - WPM is 160 in `house_craft.yaml` and 155 in `author.py` and `lab.py`.
   - Runtime is 10–16 min in the YAML and 1,350–1,550 words (about 9–10 min) in `EAR_RULES`.
   - `open_loops_max: 2` contradicts nesting.
   - Judge roles point to superseded models.
   - `runtime.DEFAULT_ROLES` and `engine.DEFAULT_MODELS` duplicate role lists with different models.
3. **The bar is set wrong in code.** `author.py` treats "won vs generic by margin" as `READY`. Replace it with `beats_champion and gold_ok and gates_ok`. Keep the generic baseline only as a smoke test (cheap, 2 judges).
4. **Spend is going to the wrong places.** ep02's lab spent $2.26 of $2.56 on A/B verdicts against a baseline that always loses. Move that money to generation (candidates) and to the table read. Whole-script A/Bs with 4 judges × 2 orders × ~3k words are the most expensive calls per unit of information. Window-level and moment-level pairwise judgments are about 10× cheaper and say *where* to fix.
5. **`beats` runs at `effort="low"`.** The structural call is the one that should think hardest. Raise it, and make it the S2 architect.
6. **Retention guesses are stored and averaged** (`keep_30s` and so on in `ab.md` and `script_result.json`). Stop reporting them as numbers, or label them clearly as ordinal. They look like data and are not.
7. **Prompt caching.** Facts, story material and spine are resent on every call (drafts, revisions, lint fixes, rubric). Put them in a stable prefix with cache-control (OpenRouter passes Anthropic cache breakpoints through) to cut S4–S6 input cost by about 70–90%.
8. **Display twin.** A separate model call (`display` role) rewrites numerals sentence by sentence. With the directed-script schema, the writer emits `vo` and `display` together per sentence and code verifies parity. That saves a call and removes a drift class.
9. **Facts leaking into narration.** The pipeline script narrates its own verification. Add the narrated-verification ban (§4.8) and move source attribution to `visual.on_screen` source tags.

---

## 6. Sources

**Retention and YouTube practice**
- [YouTube Help: key moments for audience retention](https://support.google.com/youtube/answer/9314415)
- [Tubefilter on the leaked MrBeast guide](https://www.tubefilter.com/2024/09/17/mrbeast-internal-production-guide-leaked-key-points/)
- [OMR](https://omr.com/de/daily/mrbeast-doc-pdf-leak)
- [Alexander Jarvis](https://www.alexanderjarvis.com/memo-how-to-succeed-in-mrbeast-production/)
- [Zack Chewning](https://zackchewning.substack.com/p/content-lessons-from-the-1-youtubers)
- [Galloway, Colin and Samir panel transcript](https://thetranscriptdesk.substack.com/p/the-youtube-playbook-in-37-minutes)
- [Kallaway hook summary](https://sozai.app/transcript/create-irresistible-hooks-blow-content/)
- [Veritasium clickbait summary](https://sozai.app/transcript/clickbait-unreasonably-effective/)
- [CMU on Golman and Loewenstein](https://www.cmu.edu/dietrich/news/news-stories/2021/golman-click.html)
- [Johnny Harris on How I Write (episode listing)](https://podwise.ai/episodes/3299864)

**Craft canon**
- [Parker and Stone, via Cracked](https://cracked.com/article_43358_trey-parker-and-matt-stones-surprise-nyu-class-contains-some-great-writing-advice.html)
- [Tony Zhou, via No Film School](https://nofilmschool.com/2015/04/tony-zhou-storytelling-video-essay-f-fake-therefore-but-and-then)
- [McKee, "Do your scenes turn?"](https://mckeestory.com/do-your-scenes-turn/)
- [Harmon's Story Circle (StudioBinder)](https://studiobinder.com/blog/dan-harmon-story-circle)
- [Save the Cat midpoint](https://savethecat.com/about-the-beats/cracking-the-midpoint-the-false-victory)
- [Hitchcock and Truffaut (No Film School)](https://nofilmschool.com/alfred-hitchcock-and-francois-truffaut-explain-surprise-vs-suspense)
- [Ira Glass (Story Center)](https://www.storycenter.org/storycenter-blog/blog/2013/7/1/ira-glass-on-storytelling)
- NPR Training: [print to radio](https://www.npr.org/sections/npr-training/2025/05/30/g-s1-65814/the-journey-from-print-to-radio-storytelling-a-guide-for-navigating-a-new-landscape) and ["Would you say it that way?"](https://www.npr.org/sections/npr-training/2025/05/31/g-s1-66074/would-you-say-it-that-way-tips-on-writing-for-your-voice)
- Parasocial research: [Scientific Reports 2024](https://link.springer.com/10.1038/s41598-024-58069-9) and [QJM 2025](https://www.jstage.jst.go.jp/article/marketing/45/3/45_2025.032/_html/-char/en)

**Models and benchmarks**
- [lechmazur/writing (read directly)](https://github.com/lechmazur/writing)
- [EQ-bench/creative-writing-bench (read directly)](https://github.com/EQ-bench/creative-writing-bench)
- Aggregators: [benchleader](https://www.benchleader.com/benchmarks/eqbench_creative_writing) and [llm-stats](https://llm-stats.com/benchmarks/creative-writing-v3)
- [Surge Hemingway-bench](https://surgehq.ai/blog/hemingway-bench-ai-writing-leaderboard)
- OpenRouter `GET /api/v1/models` (pulled 2026-12-18; 432 models)

**Story generation and judging research**
- [Dramatron](https://arxiv.org/abs/2209.14958)
- [Re3](https://arxiv.org/abs/2210.06774)
- [DOC](https://aclanthology.org/2023.acl-long.190)
- [STORM](https://arxiv.org/abs/2402.14207)
- [Agents' Room / Tell Me A Story](https://arxiv.org/abs/2410.02603)
- [Verbalized Sampling](https://arxiv.org/abs/2510.01171)
- [LitBench](https://arxiv.org/abs/2507.00769)
- [Art or Artifice](https://arxiv.org/abs/2309.14556)
- [Can AI writing be salvaged? (LAMP)](https://arxiv.org/abs/2409.14509)
- [Judging the Judges](https://arxiv.org/abs/2406.07791)
- [Creative homogeneity across LLMs](https://arxiv.org/abs/2501.19361)
- [Antislop](https://arxiv.org/abs/2510.15061)
- [slop-score](https://github.com/sam-paech/slop-score)
- [PleIAs/YouTube-Commons](https://huggingface.co/datasets/PleIAs/YouTube-Commons) (not recommended; see §3.7)

**Network note.** Page reads were refused for eqbench.com, tubefilter.com and werd.io in this session. Claims about those pages come from search excerpts. To verify verbatim, allow `eqbench.com` and `www.tubefilter.com`.
