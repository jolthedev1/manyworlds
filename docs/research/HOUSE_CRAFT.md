# House craft: what we adopt from the best channels, and why

*2026-12-17.*

**Inputs**
- **[REFERENCE_CHANNELS.md](REFERENCE_CHANNELS.md):** data on 25+ channels, outlier analysis, and the thumbnail study.
- **The cited craft canon (§8):** Ira Glass, Hitchcock and Truffaut, Walter Murch, Mayer's multimedia principles, the leaked MrBeast guide, Paddy Galloway and Creator Hooks.
- **Our own ep01 lab:** `examples/ep01_airline_bank/script_lab/`.

**Machine-readable version:** `studio/craft/house_craft.yaml`.
- `studio/craft/__init__.py` loads it and runs `lint()` and `rubric_total()`.
- `studio/script_engine/craft.py` puts it into writer prompts.

Evidence labels are the same as in REFERENCE_CHANNELS: **[data]**, **[thumb]**, **[cited]**, **[obs]**. Unlabelled recommendations are our judgement.

---

## 0. Honest diagnosis: where the holes are

Ranked by how much each one costs us. Ep01 is the test case.

| # | Hole | Evidence | Cost |
|---|---|---|---|
| 1 | **Topic and angle discovery.** We never checked what already exists. | Wendover's *How Airlines Quietly Became Banks* has 7.37M views on our exact premise. At least 10 slop channels uploaded "Why Airline Miles Are Worth More Than the Airline" variants in the last ~5 months, with 2–226 views each [data]. | Our packaging reads as a copy, to people and to any similarity-based system. |
| 2 | **Format length and economics.** | Ep01 runs 3:53. Every reference channel's median is 6.7 min or more, and faceless explainers cluster at 13–20 [data]. Mid-rolls need 8 min or more [cited]. | No mid-roll revenue, and too little room for people, scenes or a midpoint. |
| 3 | **Mechanism without people.** | The only human in ep01 is Kirby, with one quote and no arc. Every outlier in the sample has a person, a rivalry or a named villain: Rockefeller 9.5×, the Bedroom Trader 18.8×, Root Beer Wars 4.2×, Tata's "one vote" 178× [data]. | This is what "basic and cookie cutter" feels like: an explanation, not a story. |
| 4 | **Machine-cadence rhetoric.** | `lint()` on ep01 finds two contrastive negations ("United wasn't bragging. It was asking."; "That's not a coupon anymore. That's a currency."), plus "Not a plane. Not a ticket.", and an announced list ("The first answer… The second… The third…"). Rhythm is fine (mean 10.3 words, stdev 7.0). | These are the exact tics viewers now associate with AI scripts. The prose is clean but templated. |
| 5 | **No visual spine.** | Each beat gets its own picture. There is no persistent diagram or token system like Historia Civilis's squares, Kings and Generals' map, or Wendover's icon set [obs]. The ep01 learnings note that "data cards animate once and then sit still". | Viewers can't track the deal, and the visuals don't accumulate meaning. |
| 6 | **No franchise frame.** | Every efficient channel has one: WSJ *The Economics Of*, Modern MBA's "THE ECONOMICS OF" lock-up, Company Man's "…What Happened?", Casual Economics' "in 12 Minutes" [data; thumb]. | Every title and thumbnail is invented from scratch, and the feed never learns our format. |
| 7 | **No sonic identity.** | The music is synthesized from a planner (ep01 learnings). ColdFusion and LEMMiNO own their sound [cited; obs]. | The videos sound generic. |

**What is already strong and must be kept:**
- **The fact gate.** Every claim goes to a filing line, and there is a do-not-say list.
- **Documents on screen**, highlighted as they are read. This is the Johnny Harris and WSJ move, and the best picture we have.
- **Word-anchored cuts**, and an adversarial critic.

The fact gate is our edge over slop. The fix is to add story, packaging and pictures on top of it, not to loosen it.

---

## 1. Topic, angle and packaging (title and thumbnail first)

### 1.1 Rules
1. **Package before writing.** Draft 20 title and thumbnail pairs before the script. The best pair defines the hook: the first 20 seconds must pay its promise. This is the MrBeast guide's "first minute meets the thumbnail" ([Tubefilter](https://www.tubefilter.com/2024/09/17/mrbeast-internal-production-guide-leaked-key-points/), authenticity reported, not confirmed), and Aprilynne Alter's "plot promise" ([summary](https://chat.skool.com/creatorboost/another-goldmine-aprilynne-alter-on-crafting-killer-youtube-intros)).
2. **The topic test.** It takes all five:
   - **(a) A mass-familiar subject.** WSJ's 4–5M hits are Aldi, Chick-fil-A and 7-Eleven. Its 86–199K duds are flowers, Carhartt and Build-A-Bear [data].
   - **(b) One counter-intuitive operating fact**, sayable in about 8 words.
   - **(c) A person or rivalry** to carry it.
   - **(d) A primary document** that holds the proof.
   - **(e) It passes the saturation check.**
3. **The saturation check.** It is in the YAML and done by hand, with a few page reads. Search YouTube for the three closest phrasings:
   - An incumbent with more than 1M views on the same premise within 5 years means **change the angle**.
   - Five or more uploads in 6 months with the same phrasing and fewer than 1K views each is a **slop cluster**. Avoid its words entirely.
4. **Title formulas** that produced outliers in our sample are in REFERENCE_CHANNELS §2.1 and in the YAML `packaging.title_formulas`, with their ratios.
   - The strongest for our sourcing are the **brand paradox**, **one small thing**, **the underdog who beat the giants** and **person plus superlative**.
   - Dead or saturated: "The Untold Story of…", "The CRAZY/INSANE/DARK Truth…", and CAPS words [data].
5. **Title and thumbnail split the job.** WSJ's thumbnails carry no headline. Modern MBA's thumbnail text is a franchise lock-up, not the title. Wendover's airline thumbnail says "Why Airlines Don't Make Money Flying" while the title says "How Airlines Quietly Became Banks" [thumb].
6. **Whisper, don't shout.** MegaloMedia's "They own everything." (a lowercase sentence with a full stop, on an anonymous building with a tiny "BlackRock" label) pulled 55.9× its channel median [thumb; data]. This fits our calm-analyst persona better than red banners.

### 1.2 A franchise frame for Line Item
The channel is called **Line Item**, and our best asset is a highlighted line in a real document. So make that the format:
- **Every episode is built around one line item:** the sentence in a filing, court record or hearing transcript that explains everything.
- **Thumbnail lock-up:**
  - the LINE ITEM mark;
  - one highlighted line from the document, with 2–4 words legible at 168 px;
  - the real object (card, storefront, plane) behind it.
- **Feed effect:** it teaches the feed our format the way "THE ECONOMICS OF" does for Modern MBA [thumb].

Vary the format inside the frame, so the channel is never one template (§5):

| Format | Length | Engine |
|---|---|---|
| **Case file** | 10–14 min | One company, one line item, a paradox |
| **The deal / the person** | 14–20 min | A person-centred story, with archives and court records |
| **"[Crisis] in 12 minutes"** | 12 min | A canonical event, compressed (the Casual Economics model, 16.2× [data]) |
| **Compilation** | 45–70 min | Six or more episodes on one theme (WSJ's compilations reach 12.7M [data]) |

### 1.3 Length and economics
- **Flagships run 10–16 min.** That clears the 8-minute mid-roll threshold ([YouTube Help 6175006](https://support.google.com/youtube/answer/6175006)) and sits where faceless explainers cluster [data].
- **Never under 6 min.**
- **Don't pad.** A 12-minute ep01 needs more *story* (scenes, people, the cage as a heist, the copycats, what happened to members), not more mechanism.

### 1.4 Repackaging ep01
The slop cluster owns "worth more than the airline", and Wendover owns "airlines became banks". The part nobody else has is the 2020 deal itself, and the viewer's stake in it.

**Title candidates** (each checked against the fact base's do-not-say list):

| Title | Formula |
|---|---|
| **United Borrowed Billions Against Your Frequent Flyer Number** | stat + you |
| **The Day United Pawned Its Frequent Flyers** | one moment |
| **Why Banks Lent $6.8 Billion Against Airline Miles** | brand paradox |
| **The Loan That Put Your Name in the Cayman Islands** | one small thing. Accurate only if worded "the rights to member data went into a Cayman company". Keep it as a thumbnail idea, not a claim. |

**Thumbnail concept**
- A real MileagePlus-style member card, with the member-number field highlighted in our spot red, sitting inside a drawn padlock or cage.
- Small sentence-case text: "collateral."
- Alternative: the highlighted filing line "member name and contact information, MileagePlus numbers" with the text "that's you."

---

## 2. Script structure and line-level writing

### 2.1 Structure: what top channels share [obs; cited canon]
1. **A scene first, mechanism later.**
   - LEMMiNO and Magnates open in a moment. Fall of Civilizations opens on a primary-source reading. WSJ opens with a striking stat over the iconic object [obs].
   - Our rule: a date, a person, an object, a clock running. Pay the click by 0:20, state the question by 0:30, and raise the stakes to the viewer by 0:45.
2. **The question ladder.**
   - Ira Glass's two building blocks are the anecdote (a sequence of actions, which pulls you forward) and "bait": constantly raise questions and answer them ([This American Life](https://www.thisamericanlife.org/extras/ira-glass-on-storytelling); [summary](https://www.visakanv.com/archives/2013/03/19/building-blocks-of-storytelling-ira-glass/)).
   - Each act opens on a question the viewer now has, and closes with a turn that raises the next.
   - Beats link with "but" and "therefore" (Parker and Stone, already in `craft_notes.md`).
3. **Suspense over surprise.**
   - Hitchcock's bomb under the table: show the audience the danger the characters face, and you get sustained tension instead of a jolt ([No Film School](https://nofilmschool.com/alfred-hitchcock-and-francois-truffaut-explain-surprise-vs-suspense); [Bordwell](https://davidbordwell.net/blog/2013/11/29/hitchcock-lessing-and-the-bomb-under-the-table/trackback/)).
   - In ep01: tell the viewer that United could kill the program tomorrow *before* explaining the cage.
4. **People with wants, taken from the documents.**
   - Signatories, executives, lenders, regulators and the member are the cast. Their quoted filing language is their dialogue.
   - The OverSimplified principle, without the cartoons: every actor gets a want and a voice [obs].
5. **A midpoint reversal and escalating scale**: one swipe, one company, an industry, your wallet.
6. **Re-engagement at about 3 and 6 minutes** (MrBeast guide [cited, disputed]). A turn at least every 60 s, targeting 30–45 s. At most two open loops, closed within about 5 min (a practitioner rule).
7. **An ending that answers in one line**, calls back to the opening image changed, and leaves the viewer something to notice tomorrow.

**Why the generic "YouTube script" repos make it worse.**
- Public script-generator skills encode exactly the cookie-cutter moves. Examples: a "roadmap teaser" ("We'll cover X, Y, and Z"), "We'll get there", "Okay, story time", and a scheduled CTA ([example skill, CC BY 4.0](https://raw.githubusercontent.com/calebvbi/creator-skills-samples/main/skills/long-form-script-system/SKILL.md)).
- They produce scripts that sound like every other channel. Our banned list removes those moves.
- The useful canon is older: radio (Glass), suspense (Hitchcock), editing (Murch) and learning science (Mayer).

### 2.2 Line level
- **Rhythm targets.** Mean 9–14 words per sentence, stdev at least 5, at least one rolling sentence of 20+ words per ~150 words, no more than 3 fragments in a row, and no more than 0.7 questions a minute.
- **The tics to cap**, each at 1 per script:
  - contrastive negation ("It wasn't X. It was Y.");
  - "Not X. Not Y.";
  - announced numbered answers;
  - "Then…" chains;
  - "It turns out".
- **Banned phrases:** 47 in the YAML, plus the script engine's built-in list.
- **Numbers.** One per sentence, three per 20 s, and each headline number gets one tangible conversion (per day, per person, against something known).
- **Humour every 60–90 s.** Understatement, deadpan juxtaposition, or euphemism translated. Plan ironic cutaways in the SHOW cue: How Money Works' cheapest engine [obs], and Patrick Boyle's tone [obs].

### 2.3 Before and after, rewritten from OUR ep01 script

Every fact below is from the verified fact table in `review.md`. "Fourteen and a half million a day" is our own exact arithmetic ($5.33B ÷ 365). `lint()` passes the rewritten passage (mean 12.9 words, stdev 6.0, no pattern hits). The original trips `contrastive_negation`, `numbered_answers` and `questions_per_minute`.

**1. Hook: math first becomes scene first.**
> BEFORE: "In June twenty twenty, United Airlines did some math in public. Take one part of the company. Multiply what it earned in twenty nineteen by twelve. Answer: about twenty-two billion dollars…"
>
> AFTER: "June twelfth, twenty twenty. Scott Kirby has been chief executive of United Airlines for twenty-three days. Most of the airline's planes are parked. It is burning through about forty million dollars of cash a day. Three banks, Goldman Sachs, Barclays and Morgan Stanley, have just agreed to lend it five billion dollars. Against the one thing United owns that kept bringing in cash while the planes sat still. / Three days later, United put a price on that thing: about twenty-two billion dollars. On the day the banks signed, the stock market had valued every share of United, combined, at about eleven and a half billion. United's price for that one piece was nearly twice the whole airline's stock. It was the frequent flyer program. If you had a MileagePlus account, your name was in the deal."

*Why:*
- There is a person, a clock and a room.
- The thumbnail numbers land by about 0:35, and the stakes reach the viewer by about 0:45.
- The reveal is withheld for one beat (suspense), then paid.
- To land the numbers by 0:20, trim the first paragraph to its first three sentences. That is a judgement call to make on the read.

**2. The contrastive tics become plain statements with a turn.**
> BEFORE: "And United wasn't bragging. It was asking." / "That's not a coupon anymore. That's a currency."
>
> AFTER: "It is a currency United prints itself, redeemable for whatever United decides a seat is worth that day. Its own investor slide calls that 'full discretion'."

*Why:* the filing's own words do the reveal. The cadence was the tell, not the idea.

**3. The number avalanche becomes one number, made tangible.**
> BEFORE: "In twenty nineteen, selling miles brought in about five point three billion dollars, more than seventy percent of it from partners. And United expected about one mile in seven to never be spent at all."
>
> AFTER: "In twenty nineteen, United sold about five point three billion dollars of miles. That's roughly fourteen and a half million dollars a day, mostly paid by Chase and other partners. … It also expected about one mile in seven never to come back. Most central banks would kill for terms like that. This one has a drinks cart."

*Why:*
- One spoken figure per sentence, plus a per-day conversion. The 71% goes on screen.
- The best joke in the lab ("a central bank, with a drinks cart") gets a set-up that makes it land.

**4. The announced list becomes a lender's interrogation.**
> BEFORE: "Why would you take that bet? The first answer is in the swipe… The second answer sounds wrong… The third answer is history."
>
> AFTER: "So take the banks' seat for a minute. Before you lend five billion dollars against a frequent flyer program, you would want to know who on earth is still paying for miles when nobody is flying." *[swipe evidence]* "You would expect that money to dry up in a pandemic. In April and May of twenty twenty, miles earned by flying United fell ninety-seven percent. The program's cash flow went up by about eighty percent." *[SILENCE 1.0 s; then the honest footnote]*

*Why:* each piece of evidence answers the lender's *next* worry, so the viewer predicts nothing and keeps asking.

**5. The objection becomes the bomb under the table.**
> BEFORE: "You're almost convinced. But lenders assume the worst. What stops United from moving the money, or killing the program? So United built a cage."
>
> AFTER: "There is one problem, and every lender at the table can see it. The program belongs to United, and United can rewrite the rules whenever it likes: make miles worth less, move the money, or shut the whole thing down. So the lawyers built a cage."

*Why:*
- Name the danger concretely, and then each bar of the cage pays off one named fear: the Cayman company, the daily sweep, shutdown as a default.
- It runs as a heist in reverse, a natural visual set piece for the spine diagram (§3).

**6. Ending: keep it, and add the callback.**
> BEFORE (strong already): "…For most of its ninety-four years, United sold tickets. When the trips stopped, it borrowed against the promise of one."
>
> AFTER: open the final act on the viewer's card again (the opening object, now changed). "United paid every dollar back by July twenty twenty-five." *[NEEDS SOURCE before use: that the security interest in member data was released on repayment. If it is confirmed, add: "Your name stopped being collateral."]* Then keep the existing last two lines, and hold 1 s of silence.

**7. Kirby gets an arc.**
- Seed him in the hook (23 days in).
- Pay him off in act 5: "That July, Kirby told investors the airline had completed the largest debt financing deal in aviation history. Not a bad first quarter."
- He is now a character, and the dry button is the humour beat.
- Flag K in `review.md` still applies: show the release with the $6.8B bullet in the same frame.

---

## 3. Visual grammar and editing

1. **One SPINE diagram per episode** that is built once and modified, never redrawn.
   - Historia Civilis's coloured squares and Kings and Generals' unit map work because viewers learn the grammar once and then track complex moves without narration [obs].
   - **The ep01 spine is the Money Pipe:**

     | Act | What the Money Pipe shows |
     |---|---|
     | 1 | Card swipe, then Chase, then MileagePlus, then United. Flow rate is pipe thickness. |
     | 2 | The "planes" side of the pipe dries to a trickle, but the MileagePlus node keeps filling (−97% vs +80%). |
     | 3 | A cage (padlock) drops around the MileagePlus node, which is relabelled with a Cayman flag. A lender valve taps the pipe "daily". A red tripwire on "shutdown" is labelled DEFAULT. |
     | 4 | The diagram duplicates three times (United, Delta, American) and the valves sum to about $26B. |
     | 5 | The cage lifts (repaid), but a reservoir labelled "$7.8B of miles owed" stays. |

2. **A token system.** Each actor has one token for the whole episode, and recurring actors keep it across episodes:
   - United is a blue seal; Chase is a green banknote token; the lender is a grey ledger; the member is a red card.
   - Seals and engravings fit the Engraved Ledger look ([QUALITY_RESET](../QUALITY_RESET.md)).
   - Tokens are drawn in code, with no likeness risk.
3. **A home base: the document desk.**
   - Every act starts or ends on the desk. The highlighter moves on the spoken words, which is the Johnny Harris "visible investigation" [obs; cited maps].
   - It already tested as our best picture (ep01 learnings).
4. **Mayer's principles as edit rules** ([Mayer overview PDF](https://www.unh.edu/teaching-learning-resource-hub/sites/default/files/media/2023-06/itow-research-based-principles-for-designing-multimedia-instruction-mayer.pdf)):
   - **Temporal contiguity:** a graphic builds on its word.
   - **Signalling:** highlight exactly what is being said.
   - **Coherence:** no decorative stock (18 of 19 tests positive).
   - **Redundancy:** no full-sentence captions over narrated graphics. This matches the owner's caption direction.
5. **Murch's Rule of Six.** Cut for emotion first (51%), then story and rhythm. Eye-trace and screen geometry come last ([StudioBinder](https://www.studiobinder.com/blog/walter-murch-rule-of-six/)). A technically clean cut that kills the beat's feeling is wrong.
6. **Scale as camera movement**, not as new cards. Zoom out from one swipe to $5.3B to $26B on the same spine.
7. **Pacing.**
   - Median shot 3–5 s. Nothing holds over 8 s without internal motion.
   - Documents hold at least 3 s and settle 1.5 s (the existing `cut_qc` rules).
   - Transitions are motivated (match on shape, number or line). No stock whooshes.
8. **One grade per act**, with the light shifting at the midpoint. **Ironic cutaways** are planned in the script.
9. **AI imagery stays under about 25% of runtime and never depicts real people or events** ([QUALITY_RESET](../QUALITY_RESET.md); [CHANNEL_STYLES_STUDY §3–4](CHANNEL_STYLES_STUDY.md)).

---

## 4. Audio

- **Narrator delivery.**
  - Averages 150–165 wpm. Slows to about 120 on reveals and quoted filing lines (the Fall of Civilizations "reading" register [obs]). Speeds to about 180 in montage.
  - Pause 0.4–0.8 s before a headline number and 0.8–1.2 s after a reveal.
  - Guo, Kim and Rubin's analysis of 6.9M MOOC sessions found engagement fell sharply after about 6 minutes for lecture-style video, and was higher with faster, more enthusiastic speakers ([paper](https://up.csail.mit.edu/other-pubs/las2014-pguo-engagement.pdf); speaking-rate detail via secondary summaries).
  - Our longer target is justified only because story structure, not lecture, carries it.
- **The voice upgrade.** It is cheap relative to everything else, so A/B two or three voices on the same 60-second hook against the bored-viewer panel before committing.
  - Prefer a voice that can do **dry**: low pitch variance on statements, a real smile on the joke.
  - Consider a hired human narrator for flagships. That is also a monetisation hedge (§5).
- **Music.**
  - One cue per act (4–6 per flagship).
  - The music **drops out on the biggest reveal**: silence is the loudest cue. This is Johnny Harris's move [obs].
  - A 2–4-note **house motif** at the open, the midpoint and the end. ColdFusion's own score is its brand [cited].
  - Licensing is in [MEDIA_PROVIDERS_2026](MEDIA_PROVIDERS_2026.md): no Suno or Udio, no MusicGen weights (non-commercial); ACE-Step needs care with variant licences.
- **SFX.** Diegetic and sparse: paper, stamp, register, aircraft. One accent per visual event.
- **Mastering.** About −14 LUFS integrated, two-pass (already built).

---

## 5. Monetisation risk notes

The owner accepts demonetisation risk for quality. These notes separate the risks worth taking from the ones that would cost the channel for nothing.

| Risk | Rule / evidence | Our stance |
|---|---|---|
| **Inauthentic content.** Mass-produced, repetitive or template-based content is not monetisable. The 2025 rename and the July 2026 clarification list "generic, repetitive or template-based" content. Enforcement is channel-level, and reportedly cluster-level. | [Social Media Today](https://www.socialmediatoday.com/news/youtube-clarifies-monetization-update-inauthentic-repeated-content/752892/), [TechCrunch 2026-07-20](https://techcrunch.com/2026/07/20/youtube-clarifies-policies-around-ai-slop-and-upsetting-videos/), [Tubefilter 2026-07-13](https://www.tubefilter.com/2026/07/13/youtube-inauthentic-content-monetization-policy-update/), [CHANNEL_STYLES_STUDY §3](CHANNEL_STYLES_STUDY.md) | **Real risk; avoid.** Franchise frame yes, template no: vary structure, length and visual engines. 2–4 flagships a month at most. The slop cluster on our ep01 topic is exactly what this policy targets, so don't look like it. |
| **AI persona on a sensitive topic.** The July 2026 clarification names AI personas presenting as experts on finance (and health or legal) as non-monetisable. Synthetic narration of original, educational content stays eligible. | [TechCrunch](https://techcrunch.com/2026/07/20/youtube-clarifies-policies-around-ai-slop-and-upsetting-videos/), [Engadget](https://engadget.com/2226445/youtube-explains-ai-slop-policy-why-some-creators-wont-get-paid/), [Search Engine Journal](https://www.searchenginejournal.com/youtube-explains-what-can-stop-a-channel-getting-paid) | **Real risk for a finance channel; design around it.** The narrator is a storyteller reading documents, not an advisor. Never give investment advice. Never invent a named "expert" host. A human narrator for flagships removes the question. |
| **Altered or synthetic content disclosure.** Required for realistic depictions of real people, places or events. Disclosure does not itself reduce reach. | [YouTube Help 14328491](https://support.google.com/youtube/answer/14328491), [YouTube blog](https://blog.youtube/news-and-events/disclosing-ai-generated-content) | **Cheap to comply.** Tick it whenever a generated image could pass as a real photo. Better still, never make one. |
| **Reused content.** Third-party footage without transformation. | [CHANNEL_STYLES_STUDY §3](CHANNEL_STYLES_STUDY.md) | Documents and archive are always shown *with* analysis (highlight, commentary). Rights ledger on every asset (owner rule). |
| **Advertiser-friendliness.** Profanity in a title or thumbnail limits ads. Strong profanity in the first 7 s is now eligible, but heavy use isn't. | [YouTube Help 6162278](https://support.google.com/youtube/answer/6162278), [Engadget](https://www.engadget.com/apps/youtube-will-no-longer-limit-ads-on-videos-that-drop-the-f-bomb-early-124519205.html) | **Worth risking only in the body**, and rarely. Fraud and collapse topics are fine. |
| **Mid-rolls.** Only on videos of 8 minutes or more. | [YouTube Help 6175006](https://support.google.com/youtube/answer/6175006) | It is economics, not policy: the 4-minute format leaves money on the table. |
| **Misleading metadata.** Titles that overclaim. | Spam and deceptive-practices policy ([CHANNEL_STYLES_STUDY §3](CHANNEL_STYLES_STUDY.md)) | Titles and thumbnails go through the fact base's do-not-say list (already a rule since ep01). |

**Risks worth taking:**
- Strong opinions about companies, once the evidence earns them.
- Dark humour.
- Long runtimes.
- Uncomfortable subjects (fraud, bankruptcy, bailouts).

---

## 6. Fifteen candidate topics for ep02+ (ranked)

**Ranking criteria:**
- the topic test (§1.1);
- primary-document strength;
- a proven outlier formula;
- continuity with ep01's audience (airlines, cards, loyalty);
- art fit with the Engraved Ledger look.

**Every one still needs the saturation check and a fact base before scripting.** Facts named here are leads to verify, not claims.

| # | Working title | Formula | Primary documents | Thumbnail concept |
|---|---|---|---|---|
| 1 | **The Man Who Bought Unlimited First Class for Life** | underdog vs. giant | American Airlines AAirpass sold in the 1980s; the airline later revoked a lifetime pass, and the holder sued. Federal court filings. | A gold pass card with a tally counter of flights; text "for life." |
| 2 | **Every Time You Pay Cash, You Fund Someone's Free Flight** | stat + you, a sequel to ep01 | Federal Reserve Bank of Boston research on card-rewards cross-subsidies (public domain); Fed interchange data | A cash register drawer with bills flowing into a boarding pass; text "you paid." |
| 3 | **The Night J.P. Morgan Locked the Bankers in His Library** | one moment, person | Panic of 1907; LoC photos and newspapers; Pujo Committee hearings (public domain) | An engraved library door with a key in the lock; text "nobody leaves." |
| 4 | **Hertz Tried to Sell Stock It Said Could Be Worthless** | stat then paradox | 2020 bankruptcy-era prospectus language; SEC and court record | The highlighted prospectus line on Hertz-yellow; text "could be worthless." |
| 5 | **The Christmas Southwest Airlines Broke** | one moment | DOT consent order and penalty for the December 2022 meltdown; Senate hearing | A departure board of all-red CANCELLED; text "16,700?" (verify the figure) |
| 6 | **The Hedge Fund Manager Who Bought Sears From Himself** | person + paradox | Sears/ESL/Seritage filings; bankruptcy court record | The Sears catalogue cover with one name circled in red; text "the buyer." |
| 7 | **Adam Neumann Charged WeWork Millions for the Word "We"** | one small thing | WeWork S-1 (2019) trademark disclosure | The letters "We" as a price tag; text "$5.9M" (verify) |
| 8 | **Amazon Didn't Kill Toys "R" Us** | myth reversal | LBO debt in public SEC filings (the company was a registrant through its bonds) | An empty toy-store aisle with a giant interest-payment receipt; text "the debt did." |
| 9 | **The Brothers Who Tried to Corner the World's Silver** | person + superlative | Hunt brothers 1979–80; CFTC report; congressional hearings | A stack of silver bars with a cowboy hat on top; text "all of it." |
| 10 | **The Day United Airlines Handed Its Pensions to the Government** | one moment, ep01 continuity | United's 2005 pension termination; PBGC releases and court filings | A pension statement stamped "TRANSFERRED" in red over the United seal |
| 11 | **Where Your Ticketmaster Fee Actually Goes** | brand paradox | DOJ v. Live Nation complaint (2024, public domain) | A ticket stub with a fee line longer than the ticket. (WSJ has a Live Nation episode, so the angle must differ.) |
| 12 | **Twinkies Died Twice and Made Someone Billions** | stat then paradox | Hostess 2012 liquidation; later public filings; the Smucker acquisition 8-K | A single Twinkie on a velvet cushion; text "twice." |
| 13 | **The Week America Shut Every Bank** | canonical in N minutes | 1933 bank holiday; FDR's fireside chat (public-domain audio, National Archives); Federal Reserve history | A bank door with a hand-lettered CLOSED sign, engraved; text "every one." |
| 14 | **Spirit Airlines Went Bankrupt Twice in a Year** | stat then paradox | Chapter 11 filings in 2024 and 2025 (verify); 10-Ks | A yellow plane split in two with two court stamps |
| 15 | **Resort Fees Were Invented to Hide the Price** | brand paradox | FTC junk-fees rule-making record (public domain) | A hotel receipt with the fee line highlighted; text "hidden." |

**Order of attack:**
- **#1 and #2 next.** They keep ep01's audience (airlines and cards), rest on court and Fed documents, and fit two proven formulas (underdog, stat + you).
- **#3 and #13** are the strongest fits for the Engraved Ledger archive look.
- **#4 and #7** are the funniest. The documents themselves are the joke.

---

## 7. Execution plan (craft workstream)

1. **This week: re-cut ep01 as a 10–12-minute flagship.**
   - Repackage it (§1.4).
   - Restructure it: scene-first hook; the lender's interrogation; the cage as a heist; the copycats; the members' aftermath.
   - Build the Money Pipe spine as one Remotion/Manim component, driven by beat state.
   - Pick a narrator via the panel test.
   - Add the house motif.
   - Gate the script with `lint()`, then with the bored-viewer panel (`personas` and `critic_rubric`, already consumed by `studio/script_engine`).
2. **Ep02 packaging-first.**
   - Run the saturation check on candidates #1 and #2.
   - Write 20 title and thumbnail pairs, then the fact base, then the script.
3. **After each publish, calibrate.**
   - Compare the real retention curve with the panel's predicted exits.
   - Adjust `reveal_cadence` and the rubric weights in the YAML. They are judgement until real curves exist.
4. **Small tools worth building:**
   - a saturation-check template (manual, a few searches);
   - a `spine` renderer component with token state per beat;
   - `lint()` wired into the writers' room as a hard gate on banned patterns.

---

## 8. Sources (craft canon and policy; channel data sources are in REFERENCE_CHANNELS)

- Ira Glass on storytelling: https://www.thisamericanlife.org/extras/ira-glass-on-storytelling ; summary https://www.visakanv.com/archives/2013/03/19/building-blocks-of-storytelling-ira-glass/
- Hitchcock/Truffaut on suspense vs surprise: https://nofilmschool.com/alfred-hitchcock-and-francois-truffaut-explain-surprise-vs-suspense ; https://davidbordwell.net/blog/2013/11/29/hitchcock-lessing-and-the-bomb-under-the-table/trackback/
- Walter Murch, Rule of Six: https://www.studiobinder.com/blog/walter-murch-rule-of-six/ ; https://nofilmschool.com/2016/11/6-rules-good-cutting-according-oscar-winning-editor-walter-murch
- Mayer, multimedia principles: https://www.unh.edu/teaching-learning-resource-hub/sites/default/files/media/2023-06/itow-research-based-principles-for-designing-multimedia-instruction-mayer.pdf
- Guo, Kim, Rubin (2014), MOOC video engagement: https://up.csail.mit.edu/other-pubs/las2014-pguo-engagement.pdf
- MrBeast production guide (leaked; authenticity reported): https://www.tubefilter.com/2024/09/17/mrbeast-internal-production-guide-leaked-key-points/ ; https://simonwillison.net/2024/Sep/15/how-to-succeed-in-mrbeast-production/
- Paddy Galloway on storytelling over retention tricks: https://blog.youtube/creator-and-artist-stories/creator-insider-paddy-galloway-youtube-ab-testing-ask-studio/ ; https://podcast.creatorscience.com/paddy-galloway/
- Creator Hooks (Jake Thomas), title emotions: https://podcast.creatorscience.com/jake-thomas-2/
- Aprilynne Alter, intro "plot promise" (secondary summary): https://chat.skool.com/creatorboost/another-goldmine-aprilynne-alter-on-crafting-killer-youtube-intros
- Veritasium, "Clickbait is Unreasonably Effective" (packaging matters; accurate vs misleading clickbait): https://www.veritasium.com/videos/2021/8/17/we-need-to-talk-about-clickbait
- Example generic script skill (what to avoid): https://raw.githubusercontent.com/calebvbi/creator-skills-samples/main/skills/long-form-script-system/SKILL.md
- YouTube mid-roll ads: https://support.google.com/youtube/answer/6175006
- YouTube altered/synthetic disclosure: https://support.google.com/youtube/answer/14328491
- YouTube advertiser-friendly guidelines: https://support.google.com/youtube/answer/6162278 ; profanity change: https://www.engadget.com/apps/youtube-will-no-longer-limit-ads-on-videos-that-drop-the-f-bomb-early-124519205.html
- Inauthentic content: https://www.socialmediatoday.com/news/youtube-clarifies-monetization-update-inauthentic-repeated-content/752892/ ; https://www.tubefilter.com/2026/07/13/youtube-inauthentic-content-monetization-policy-update/ ; https://techcrunch.com/2026/07/20/youtube-clarifies-policies-around-ai-slop-and-upsetting-videos/ ; https://engadget.com/2226445/youtube-explains-ai-slop-policy-why-some-creators-wont-get-paid/
