# Fact base: ep02 "The AAirpass" (American Airlines' lifetime unlimited pass)

*2026-12-17. Living file: updated as research continues. Each fact has an ID used by `beats.md` and the script.*

## How this was verified (read first)

- This session's network allows **web search only**. Page fetches (Justia, LA Times, NPR, Wikipedia, FRED) were refused by the proxy, so **nothing here was read on the full original page**. Every fact below was checked through search-result excerpts of the named page, and cross-checked against at least one other outlet where possible.
- **Status labels**
  - **PRIMARY**: a court record, a company filing or release, or a Federal Reserve series, seen through search excerpts of that document.
  - **PRESS**: contemporaneous reporting (mainly Ken Bensinger, *Los Angeles Times*, "The frequent fliers who flew too much", May 5, 2012), seen through syndicated copies and outlets citing it.
  - **SECONDARY**: later write-ups (blogs, aggregators). Used only for colour, never for a load-bearing claim.
  - **CONFLICT**: sources disagree. The script uses the safe wording given.
  - **UNVERIFIED / DO NOT SAY**: kept out of the script.
- **Before publish**, someone with page access must open the two court documents (Doc 95 and Doc 130 below) and the LA Times piece, and check every on-screen quote word for word. Quotes marked *(excerpt wording)* came through a search summariser and may be paraphrased.

## Core sources

| Key | Source | URL |
|---|---|---|
| S-OP | *Rothstein v. American Airlines, Inc.*, No. 1:09-cv-02770 (N.D. Ill.), Memorandum Opinion and Order, Judge Virginia M. Kendall, June 30, 2011 (Doc 95) | https://law.justia.com/cases/federal/district-courts/illinois/ilndce/1:2009cv02770/231263/95/ ; https://docs.justia.com/cases/federal/district-courts/illinois/ilndce/1:2009cv02770/231263/95 ; Leagle copy https://www.leagle.com/decision/infdco20110701b91 |
| S-OP2 | Same case, written opinion on the counterclaims, Feb 10, 2012 (Doc 130) | https://docs.justia.com/cases/federal/district-courts/illinois/ilndce/1:2009cv02770/231263/130 |
| S-DKT | Docket summary (filed 2009; terminated Sept 20, 2012) | https://www.pacermonitor.com/public/case/10470235/Rothstein_v_American_Airlines,_Inc |
| S-LAT | Ken Bensinger, "The frequent fliers who flew too much", *Los Angeles Times*, May 5, 2012. Syndicated as "American Airlines victim of its penthouse program" | https://www.latimes.com/business/la-xpm-2012-may-05-la-fi-0506-american-airlines-20120506-story.html ; syndicated: https://archive.triblive.com/news/wire-stories/american-airlines-victim-of-its-penthouse-program/ ; https://www.pressherald.com/2012/05/10/american-targets-too-frequent-fliers_2012-05-10/ |
| S-SLATE | Slate, "The Men Who Flew Too Much" (May 2012), summarising S-LAT | https://slate.com/business/2012/05/the-men-who-flew-too-much.html |
| S-NPR | NPR, "American Tries To Take Back Unlimited Airfare" (May 8, 2012) | https://www.npr.org/2012/05/08/152286127/american-tries-to-take-back-unlimited-airfare |
| S-DMN | *Dallas Morning News*, "LA Times: American Airlines takes on holders of lifetime passes, including Dallas marketing guru Jacques Vroom" (May 7, 2012) | https://www.dallasnews.com/news/2012/05/07/la-times-american-airlines-takes-on-holders-of-lifetime-passes-including-dallas-marketing-guru-jacques-vroom/ |
| S-AAD | American Airlines newsroom, "The evolution of the AAdvantage" (centennial history) and "AAdvantage Celebrates 40 Years" (2021) | https://news.aa.com/centennial/our-stories/the-evolution-of-the-aadvantage/default.aspx ; https://news.aa.com/news/news-details/2021/AAdvantage-Celebrates-40-Years-of-Loyalty-Innovation-AADV-04/default.aspx |
| S-TERMS | AAdvantage terms and conditions (aa.com) and the AAdvantage "reservation of rights" page | https://www.aa.com/i18n/aadvantage-program/aadvantage-terms-and-conditions.jsp ; https://www.aa.com/i18n/fragments/aadvantageEnrollment/termsandconditions.jsp |
| S-FRED | Federal Reserve H.15 bank prime loan rate, annual averages (FRED RIFSPBLPNA) and the change-dates table (PRIME) | https://fred.stlouisfed.org/data/RIFSPBLPNA ; https://fred.stlouisfed.org/data/PRIME ; Fed archive https://webarchive.library.unt.edu/eot2008/20090117031323/http:/www.federalreserve.gov/releases/h15/data/Annual/H15_PRIME_NA.txt |
| S-AMR | AMR Corporation press release, Chapter 11 filing, Nov 29, 2011 | https://www.aa.com/content/images/restructuring/PressReleaseAMRandAmericanChapter11Filing.pdf ; https://www.npr.org/2011/11/29/142885598/american-airlines-files-for-bankruptcy-protection |
| S-EP01 | Our own ep01 fact base (AAdvantage financing, 2021) | `examples/ep01_airline_bank/script_lab_v3/facts.md` row 19; `docs/research/episodes/airline_bank_factbase.md` §3.3 |

## Facts

### The product (1981–1994)

| ID | Fact | Status | Source |
|---|---|---|---|
| F01 | American launched the AAirpass in **1981**. The headline product was a **lifetime, unlimited, first-class** pass for a one-time **$250,000**. | PRESS | S-LAT (via S-SLATE: "sell lifetime passes good for unlimited first-class air travel for $250,000"); https://simpleflying.com/american-airlines-aairpass/ |
| F02 | A **companion pass** cost **$150,000** more. | PRESS | S-LAT via syndicated copies; https://thehustle.co/aairpass-american-airlines-250k-lifetime-ticket |
| F03 | Holders **earned frequent-flier miles on every trip** and got lifetime **Admirals Club** membership. | PRESS | S-LAT via https://thehustle.co/aairpass-american-airlines-250k-lifetime-ticket ("Pass holders earned frequent flier miles on every trip and got lifetime memberships to the Admirals Club") |
| F04 | **Why it was sold:** American had lost money the year before, interest rates were at record highs, and its new president, **Robert Crandall**, wanted cash to expand. Rather than borrow at those rates, it sold lifetime passes. | PRESS | S-LAT via S-SLATE ("rather than borrowing the money, they hit upon a weird idea") and The Hustle. Do not give an AMR loss figure: none verified. |
| F05 | Crandall became American's **president in 1980**; chairman and CEO from 1985 to 1998. | SECONDARY (consistent) | https://www.referenceforbusiness.com/history2/74/AMR-Corporation.html ; https://www.ibtimes.com/aairpass-american-airlines-vs-passengers-who-flew-too-much-697417 |
| F06 | **Crandall's quote** to the LA Times: "We thought originally it would be something that firms would buy for top employees … It soon became apparent that the public was smarter than we were." | PRESS *(excerpt wording; consistent across FlyerTalk, IBTimes, Explore, TheBlaze, all citing S-LAT)* | https://www.ibtimes.com/aairpass-american-airlines-vs-passengers-who-flew-too-much-697417 ; https://www.explore.com/1511860/american-airlines-unlimited-flight-pass-disaster/ ; https://www.flyertalk.com/articles/when-elite-status-becomes-worthless-overnight.html |
| F07 | American **raised the price**: to **$600,000 in 1990** and to **just over $1 million in 1993**. | PRESS / CONFLICT on basis | https://simpleflying.com/american-airlines-aairpass/ ; one source says the 1990 figure included a companion pass. **Script wording:** "by the early nineties, over a million dollars", and on screen "$600K (1990) · $1M+ (1993)" with a footnote that the companion basis is unclear. |
| F08 | Sales of the unlimited AAirpass **stopped in 1994**. | PRESS | S-LAT via https://simpleflying.com/american-airlines-aairpass/ |
| F09 | **How many were sold**: sources say 28, 64–66. | CONFLICT | 28: many write-ups; 65: Texas Monthly https://www.texasmonthly.com/articles/american-airlines-wants-its-golden-tickets-back/ ; "64 other unlimited AAirpass holders" (S-LAT syndicated). **Script wording:** "a few dozen". Never a number. |
| F10 | Existing unlimited passes not revoked **remain valid**. | SECONDARY | https://en.wikipedia.org/wiki/AAirpass (excerpt). Script avoids present-tense claims about holders. |

### The money (interest rates)

| ID | Fact | Status | Source |
|---|---|---|---|
| F11 | Bank prime rate, **annual average 1981: 18.87%** (1980: 15.26%; 1982: 14.85%). | PRIMARY | S-FRED (H.15 annual) |
| F12 | Prime hit an all-time high of **21.5% in December 1980**. | PRIMARY | S-FRED change table (PRIME) |
| F13 | Prime rate annual average **1993: 6.00%**; 1992: 6.25%. | PRIMARY | S-FRED (RIFSPBLPNA) |
| F14 | **DERIVED (illustration, not a claim about American's books):** borrowing $250,000 at about 19% costs about **$47,000 a year** in interest. At 6% it costs about $15,000. | DERIVED | 250,000 × 0.1887 = 47,175; × 0.06 = 15,000. Narration says "about forty-seven thousand dollars a year" and labels it as the bank's price of the same money. |

### The buyers

| ID | Fact | Status | Source |
|---|---|---|---|
| F15 | **Steven Rothstein** bought his lifetime AAirpass in **1987**, while working in **investment banking**. | PRESS | S-LAT syndicated (TribLive): "bought his AAirpass in 1987" |
| F16 | Exact price: **$233,509.93** on **Oct 1, 1987**, after a **$16,490.07** credit for mileage on an earlier AAirpass (233,509.93 + 16,490.07 = 250,000.00). | PRIMARY-derived *(court-record detail repeated by Wikipedia and RTBF; matches S-OP's facts section per excerpts)* | https://en.wikipedia.org/wiki/AAirpass ; https://www.rtbf.be/article/la-minute-historique-en-1987-american-airlines-vend-un-pass-illimite-que-l-entreprise-va-amerement-regretter-11365936 . **On screen only after checking S-OP.** |
| F17 | Rothstein also bought a **companion pass**. Rothstein and Vroom each paid more than **$350,000** for pass plus companion. | PRESS | S-LAT syndicated; https://www.ibtimes.com/aairpass-american-airlines-vs-passengers-who-flew-too-much-697417 |
| F18 | Rothstein was **61** in 2012 and had logged **more than 30 million miles**. | PRESS | S-LAT syndicated (TribLive) |
| F19 | Rothstein on the pass: it **"kind of took hold of me."** | PRESS *(excerpt wording)* | S-LAT syndicated (TribLive) |
| F20 | Rothstein flew to **London for lunch**. He travelled **18 times in July 2004** alone (Nova Scotia, Maine, London, Los Angeles, Denver). | PRESS (NY Post via secondary) | https://www.grantwatch.com/grantnews/frequent-flyers-are-always-looking-for-ways-to-earn-air-miles/ ; London lunches: https://thehustle.co/aairpass-american-airlines-250k-lifetime-ticket . Script uses "London for lunch" once; the July 2004 count on screen only, attributed "per New York Post". |
| F21 | "About 10,000 flights" for Rothstein. | SECONDARY | https://simpleflying.com/american-airlines-aairpass/ . **Do not say.** Use "thirty million miles" (F18). |
| F22 | **Jacques Vroom** (Jacques E. Vroom Jr.), a Dallas marketing executive, paid **$356,000** for an unlimited AAirpass and companion pass on **Dec 28, 1989**. He has said he flew "not quite 38 million miles"; the LA Times put it near 40 million. | PRESS | S-DMN; https://www.dallasnews.com/news/2012/05/07/la-times-american-airlines-takes-on-holders-of-lifetime-passes-including-dallas-marketing-guru-jacques-vroom/ ; https://en.wikipedia.org/wiki/AAirpass |
| F23 | Vroom financed his pass with a **loan at 12%**. | SECONDARY | https://www.motorsearches.com/lifestyle/the-men-who-killed-the-golden-airline-ticket (excerpt). **Do not say** unless S-LAT confirms. |
| F24 | Vroom used the pass to attend his son's college football games in Maine. | SECONDARY | Wikipedia excerpt citing S-LAT. Colour only; not in the script. |

### The investigation and the clause

| ID | Fact | Status | Source |
|---|---|---|---|
| F25 | In **2007**, American's **revenue integrity** unit reviewed pass holders. It estimated that Rothstein and Vroom were **each costing the airline more than $1 million a year**. The team was led by **Bridget Cade**. | PRESS | S-LAT via https://thepointsguy.com/news/american-aairpass-steven-rothstein/ ; https://liveandletsfly.com/the-secret-story-of-american-airlines-aairpass-program/ ; https://www.texasmonthly.com/articles/american-airlines-wants-its-golden-tickets-back/ . **Script wording:** "by the airline's own estimate". It is an estimate of seats, taxes and miles, not an audited cost. |
| F26 | Investigators found Rothstein had made **3,009 reservations in less than four years**, almost always for two seats, and **cancelled 2,523**. | PRESS | S-LAT via https://archive.triblive.com/news/wire-stories/american-airlines-victim-of-its-penthouse-program/ ; https://thepointsguy.com/news/american-aairpass-steven-rothstein/ |
| F27 | The court record: American said Rothstein booked **companion seats under fictitious names**, such as **"Steven Rothstein, Jr."** or **"Bag Rothstein"**, so that he could sit next to an empty seat. Rothstein **admitted** using such names. American **warned him in April 2004**, and he stopped using them. | PRIMARY | S-OP (excerpt) |
| F28 | **Paragraph 12** of the AAirpass agreement, as the opinion describes it: if American determines that an AAirpass has been fraudulently used, American reserves the right to revoke it and all its privileges, and the holder forfeits all rights to it, **without refund**. | PRIMARY *(excerpt wording; the clause's exact text must be checked against S-OP before it goes on screen)* | S-OP |
| F29 | The agreement was governed by **Texas law**, and the court held it **fully integrated**, so it would not consider the sales agent's statements about what counted as fraud. | PRIMARY | S-OP (excerpt) |
| F30 | American **revoked Rothstein's pass on Dec 13, 2008**, at the **O'Hare** check-in counter, as he checked in for a **transatlantic** flight, with a letter citing fraudulent use. | PRESS / SECONDARY on the scene | Date and "fraudulent": S-LAT via https://thepointsguy.com/news/american-aairpass-steven-rothstein/ ; the counter scene: https://migflug.com/afterburner/american-airlines-aairpass-lifetime-unlimited-first-class-rothstein-vroom/ ; https://supercarblondie.com/american-airlines-lifetime-ticket-revoked-steven-rothstein/ . **Script wording:** "at the check-in counter at O'Hare … a flight across the Atlantic". Do not say "London" for that day (one source says London, unconfirmed). |
| F31 | **Vroom's pass was revoked first: July 30, 2008**, by a letter hand-delivered by airline security during check-in at **London Heathrow**. American said he had **sold his companion seats**. Vroom says money from companions was usually for his business advice. | PRESS | S-DMN; https://www.pressherald.com/2012/05/10/american-targets-too-frequent-fliers_2012-05-10/ ; https://www.explore.com/1511860/american-airlines-unlimited-flight-pass-disaster/ |
| F32 | American sued Vroom in **2011** in Texas state court, citing **Tariff Rule 744 (1994)**. Vroom countersued, arguing the rule post-dated his purchase. The case was frozen by the bankruptcy. | PRESS | https://www.explore.com/1511860/american-airlines-unlimited-flight-pass-disaster/ ; S-DMN |

### The court and after

| ID | Fact | Status | Source |
|---|---|---|---|
| F33 | Rothstein sued in **2009** for breach of contract; reported claim **$7 million**. | PRESS (amount) / PRIMARY (suit) | S-DKT; amount: https://migflug.com/afterburner/american-airlines-aairpass-lifetime-unlimited-first-class-rothstein-vroom/ . Script: "sued", no amount. |
| F34 | **June 30, 2011:** Judge **Virginia M. Kendall** granted **summary judgment to American** on the breach-of-contract claim. Paragraph 12 let American terminate for conduct it judged fraudulent; it was a termination clause, not a penalty; Texas law upholds contracts that give one party that discretion; and American did not breach the duty of good faith. The court did not need to reach paragraph 17. | PRIMARY | S-OP (excerpts) |
| F35 | **Nov 29, 2011:** AMR and American filed for **Chapter 11**. | PRIMARY | S-AMR |
| F36 | **Feb 10, 2012:** the court denied both sides' motions on American's counterclaims (which alleged American lost the chance to sell the companion seats), without prejudice, pending bankruptcy. **Case terminated Sept 20, 2012.** | PRIMARY | S-OP2; S-DKT |
| F37 | The parties are reported to have **settled out of court in 2012**, terms undisclosed. | SECONDARY | https://www.rtbf.be/article/la-minute-historique-en-1987-american-airlines-vend-un-pass-illimite-que-l-entreprise-va-amerement-regretter-11365936 ; Wikipedia excerpt. **Script wording:** "The case closed in twenty twelve. What, if anything, changed hands, the record I've seen doesn't say." |
| F38 | "Rothstein cost American $21 million." | UNVERIFIED | Aggregators only. **Do not say.** |

### The other 1981 promise (AAdvantage)

| ID | Fact | Status | Source |
|---|---|---|---|
| F39 | **AAdvantage launched May 1, 1981**, at first by invitation only. Safe phrasing: "one of the first" or "the first big modern" frequent-flyer program (Texas International ran one in 1979). | PRIMARY (AA) | S-AAD; S-EP01 |
| F40 | Today's AAdvantage terms let American **change the program at any time**: rules, award levels, mileage requirements, even when changes affect the value of miles already earned. Members are told they **"may not rely upon the continued availability of any award or award level"**. | PRIMARY *(excerpt wording; several versions of the page; check the current page before quoting on screen)* | S-TERMS |
| F41 | In **March 2021** American borrowed **$10 billion** against AAdvantage through a Cayman company, AAdvantage Loyalty IP Ltd. | PRIMARY | S-EP01 (8-K, closed March 24, 2021) |
| F42 | AAdvantage had **115 million members** at its 40th anniversary (2021). | PRIMARY (AA) | S-AAD |

## Market / saturation check (packaging)

- **Half as Interesting**, "The $250,000 Unlimited Flight Pass: A Terrible Mistake" (published Sept 19, 2019; ~5–7 min; about **6.3M views** in an undated aggregator snapshot). This is an incumbent with more than 1M views on the same premise within 7 years. Sources: https://thetvdb.com/series/half-as-interesting/episodes/7365495 ; https://rosetta.to/u/halfasinteresting/the-250-000-unlimited-flight-pass-a-terrible-mistake
- **Today I Found Out** has an article and an episode on the pass. https://www.todayifoundout.com/?p=43983
- **A slop cluster of Shorts**: "He Bought a $250,000 Ticket to Fly Forever. The Airline Regretted It.", "The $250,000 Ticket to Fly Forever", "He Paid $250K for a Plane Ticket That Never Ran Out", "The Airline That Sold Unlimited Flights for Life", and a long-form "American Airlines terrible Mistake". Sources: https://www.youtube.com/shorts/7loozT8vaUU ; https://www.youtube.com/shorts/1uixi23cGQM ; https://www.youtube.com/shorts/-5tVAnCbI7s ; https://www.youtube.com/shorts/bUtrByC6xhk ; https://www.youtube.com/watch?v=T7aGC6XxzSk (search listings only; nothing downloaded).
- Hundreds of articles (LADbible ran at least four in 2024–25) repeat the "terrible mistake / man cost airline $21M" frame.
- **Verdict:** the premise is saturated. Under HOUSE_CRAFT's saturation rule, ep02 must take an explicit "what they missed" angle and must avoid the wording "ticket to fly forever", "terrible mistake", "$21 million" and "regretted it".
- **What all of them miss** (checked against the excerpts of every write-up above):
  1. **The court opinion.** None of the videos found reads it. Paragraph 12, "Bag Rothstein", the April 2004 warning, Texas law and "fully integrated" come from the record.
  2. **The interest-rate logic.** The write-ups mention "high rates" in a clause. None does the arithmetic: at a 19% prime, $250,000 is worth about $47,000 a year to the airline. By 1993, at 6%, the same money was worth a third of that.
  3. **The same year, American launched AAdvantage.** The two 1981 promises have opposite contracts: one could be ended only by proving the holder broke it, and the other can be changed at any time. AAirpass holders also earned AAdvantage miles on every free trip. This is the bridge to ep01.

## Do-not-say list

- "$21 million" / "$33 million" cost figures (F38).
- "10,000 flights" (F21).
- Any exact count of passes sold (F09).
- Vroom's 12% loan (F23).
- That Vroom was charged with a crime. He was not; it was a civil suit.
- That Rothstein "lost in court" without qualification. He lost the contract claim on summary judgment; the counterclaims were never decided, and the case closed in 2012.
- That the AAirpass caused AAdvantage's discretion clauses. No source says so. Present the two contracts side by side and let the viewer see the contrast.
- AMR loss figures for 1980–81 (none verified).
- Rothstein's companion seat "given to strangers" (unverified).
- "London" as the destination on Dec 13, 2008 (F30).
- Any Crandall 1998 letter wording (two versions differ; unverified).

## Script claim map (final.txt)

Every factual sentence in `final.txt` maps to a fact ID above. Derived values and inferences are listed so the edit can see exactly where the narrator goes beyond the sources.

| Para | Claim as spoken | Basis |
|---|---|---|
| P01 | Dec 13, 2008, O'Hare counter, checking in for a flight across the Atlantic | F30 (PRESS/SECONDARY scene) |
| P01 | "He hadn't bought one in twenty-one years" | DERIVED from F15 (pass bought 1987 → 2008). Strictly, his first AAirpass predates 1987 (F16 mentions an earlier pass), so "21 years" is conservative. |
| P02 | First class, anywhere American flew, as often as he liked, for life; paid once in 1987; about a quarter of a million | F01, F15, F16 |
| P03 | No boarding pass, a letter; cancelled, no refund | F30; "no refund" is from ¶12 (F28) |
| P05 | American lost money the year before; Crandall the new president wanted cash to grow; prime averaged almost 19% in 1981 | F04, F05, F11 |
| P06 | Sell a pass for $250K, pay it back in seats; "a loan with no interest rate…" | F01. The loan framing is **the narrator's analysis**, signposted as "That's what the AAirpass really was". |
| P07 | A bank would have charged about $47K a year | F14 DERIVED |
| P07 | "a first-class seat that would have flown empty anyway costs an airline very little" | INFERENCE (general airline economics, marginal cost of an unsold seat). Not sourced to American. Hedged with "very little". |
| P07 | Companion +$150K; lounge access; miles on every trip | F02, F03 |
| P08 | Crandall quote | F06 (verify wording) |
| P09 | "Insurers have a name for this: adverse selection" | A standard economics term; narrator's framing |
| P10 | Rothstein in investment banking; bought 1987 with a companion pass; $233,509.93 after a credit | F15, F16, F17 |
| P11 | London for lunch; more than 30 million miles; "kind of took hold of me" | F20, F18, F19 |
| P12 | Vroom, Dallas marketing executive, 1989, $356,000 for both passes; close to 38 million miles by his count | F22 |
| P13 | Every trip earned miles, which could be cashed in for more free trips | F03. "Could be cashed in" is general AAdvantage mechanics. |
| P14 | $600,000 by 1990; more than a million by '93; stopped selling a year later; existing passes were for life | F07, F08 |
| P15 | Prime 6% by 1993; borrowing $250K would cost about $15K a year | F13, F14 DERIVED |
| P16 | 2007 revenue-integrity team; counting seats, taxes and miles, more than $1M a year each | F25 |
| P17 | Each paid around $350,000 for his two passes; "about three times that, every year" | F17; DERIVED (1M ÷ 350K ≈ 2.9) |
| P19 | 3,009 reservations in under four years, almost always two seats; 2,523 cancelled | F26 |
| P20 | Court record: companion seats under made-up names to sit next to an empty seat; "Steven Rothstein, Junior", "Bag Rothstein" | F27 |
| P21 | Admitted; warned April 2004; stopped; a seat it couldn't sell | F27, F36 (American's counterclaim theory) |
| P22 | ¶12 as the court describes it | F28 (verify wording) |
| P24 | Vroom, letter at Heathrow check-in from airline security, July; selling companion seat; his business-advice explanation; five months later Rothstein | F31 (Jul 30 → Dec 13 ≈ 4.5 months) |
| P25 | Rothstein sued; Judge Virginia Kendall, June 2011, sided with American; ¶12 a way to end the deal; Texas law allows that discretion; good faith found | F33, F34, F29 |
| P26 | The sales agent's statements excluded; the written contract was the whole deal | F29 |
| P27 | That November, the parent company filed for bankruptcy; the fight froze; the case closed in 2012; the record doesn't say what changed hands | F35, F36, F37 (settlement not asserted) |
| P28 | AAdvantage launched May 1, 1981, one of the first big frequent-flyer programs | F39 |
| P29 | Terms: American can change the program at any time, including award charts and miles a seat costs, even for miles already earned; "may not rely upon the continued availability of any award" | F40 (verify against the current aa.com page) |
| P30 | 2021: American borrowed $10B against it | F41 |
| P31–P32 | "The price is what you pay up front. The value is whatever the way out allows." | Narrator's thesis. Descriptive, not advice. |
