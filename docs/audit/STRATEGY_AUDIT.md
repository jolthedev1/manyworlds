# Line Item: strategy audit (December 18, 2026)

*Written from the chair of someone who has grown faceless business, finance and history channels. It is an audit, not a build: no platform code was changed. Evidence labels: **[repo]** means I read it in this repo; **[seen]** means I looked at the image myself; **[web]** means a linked source (most were search summaries, because this session can't fetch support.google.com, techcrunch.com and similar hosts); **[judgement]** means my opinion as an operator.*

---

## 0. The verdict in one paragraph

You have built a superb **factory floor** and almost no **business**. The renderer, the stage grammar, the evolving diagrams, the fact gate and the rights ledger are better than anything a faceless competitor runs. Nobody else has a fact gate that reads the 10-K and refuses to lock an on-screen quote it couldn't verify. But after roughly 48,000 lines of code (35k Python plus 12.7k TypeScript) **[repo]**:
- zero videos are published;
- zero real retention curves exist;
- zero titles have been A/B tested;
- the best episode so far (ep01 v8) was produced by a 955-line hand-written shot list (`examples/ep01_airline_bank/make_v8.py`), not by the platform;
- the automated script path's only end-to-end run ended in `NEEDS_REPAIR` on a $1.27 budget **[repo]**.

Every decision about hooks, length, pacing and packaging is still an LLM's *guess* at what viewers do. The highest-leverage move is not more craft code. It is to:
1. ship, under a franchise format;
2. close the loop with YouTube's own data;
3. spend 10–20× more on the one thing that decides views, the idea and the script, and much less on the things that don't (music generation, LoRA, sourcing adapters waiting on keys).

---

## 1. Scorecard

| Layer | Grade | One line |
|---|---|---|
| Fact gate and research integrity | **A** | A real moat. It survives the 2026 policy environment. Don't loosen it; make it visible to viewers. |
| Visual system (Stage, diagrams, motion) | **B+** | Coherent and premium in stills. The Forever Scale diagram is the best asset in the repo. Too many text cards, and too many AI "lamplight" plates. |
| Script, hand-made (ep02 final) | **B+/A-** | Genuinely good: a scene open, a person, a document twist ("if American determines"), humour ("Bag Rothstein never once complained about the legroom"). |
| Script, automated (pipeline_runs) | **D+** | An essay, not a story. Hedged to death, no protagonist, the hook buried at sentence 6. This is the "super shitty" the owner feels. |
| Packaging (titles and thumbnails) | **C-** | Excellent research docs, weak outputs. No thumbnail produced so far would win the click against Modern MBA (§3). |
| Topic and demand discovery | **D** | Saturation check yes, demand measurement no. Scout needs a key that was declined. No outlier engine running. |
| Retention design | **C** | Rules exist (midpoint flip, turns every 45 s). Nothing measures them, and nothing is calibrated against real curves. |
| Distribution (Shorts, community, end screens, playlists, SEO, chapters) | **F** | Doesn't exist. |
| Analytics feedback loop | **F** | Doesn't exist. Specced as critical (OWNER_ACTIONS C1); not built. |
| Channel identity stability | **D** | Four identities in about a week: analyst's notebook, Engraved Ledger (cream and red), Stage (navy and orange), Lamplight vector. The feed can't learn a brand that changes weekly. |
| Economics discipline | **B** | Cost logging is excellent. But the spend is pointed at the wrong place: pennies on scripts, engineering months on pictures. |

---

## 2. What drives growth for faceless documentary channels, 2025–2026

### 2.1 Packaging decides whether the video exists
- **The idea is the package.** Paddy Galloway's rule, as reported: if an idea can't be titled and thumbnailed in a clickable way, it isn't an idea ([Creator Science](https://podcast.creatorscience.com/paddy-galloway/), [Colin and Samir summary](https://www.colinandsamir.com/resources/the-new-rules-of-youtube-from-paddy-galloway)). Your HOUSE_CRAFT §1.1 already says "package before writing" **[repo]**.
- **The pipeline doesn't do it.** `studio/script_engine` goes topic → angle → script. Packaging lives in a separate module (`creative.package`, `thumbnail_concepts`) that the default script path never consults before drafting **[repo]**. The angle stage writes a one-line `title` and `thumbnail`, but nothing tests them and nothing forces the hook to pay them off.
- **YouTube's native A/B test optimizes watch time, not CTR.** It tests up to three titles, thumbnails or combinations and picks by watch-time share ([YouTube Help 16391400](https://support.google.com/youtube/answer/16391400), [SEJ](https://www.searchenginejournal.com/youtube-title-a-b-testing-rolls-out-globally-to-creators)). That is exactly the right objective for us, and it is free. **Every upload should ship with three packages from three different proposition families.** `thumbnail_concepts.FAMILIES` already encodes that idea **[repo]**.

### 2.2 Benchmarks (treat as rough; most are vendor blogs)
| Metric | Working benchmark | Source |
|---|---|---|
| CTR | 2–10% covers most channels; judge it by traffic source, not as one number | [YouMind](https://youmind.com/blog/good-youtube-ctr-and-average-view-duration-benchmarks-guide), [humbleandbrag](https://humbleandbrag.com/blog/youtube-ctr-benchmarks) |
| Intro (30 s) retention | ~60%+ still watching at 0:30 is "good"; YouTube defines the Intro metric as exactly this, and says a high value means the opening matched the title and thumbnail's promise | [YouTube Help 1715160](https://support.google.com/youtube/answer/1715160), [vidIQ](https://vidiq.com/blog/post/increase-audience-retention-youtube/) |
| Average % viewed, long-form | ~30% average; 40%+ is strong for 10–20 min educational | [Stripo/Retention Rabbit](https://research.stripo.email/youtube-benchmarks), [vidIQ](https://vidiq.com/blog/post/increase-audience-retention-youtube/) |
| Satisfaction | Surveys, likes and "worth my time" now weigh alongside watch time | [IBTimes summary of YouTube statements](https://www.ibtimes.sg/A000Nka), [AIR](https://air.io/en/trending/youtube-algorithm-in-2026-month-by-month-changes-that-affect-your-views) |

**The implication for our judges.** The A/B harness has LLMs guess "keep at 30 s / 2 min / 5 min" (ep02 final: 84/72/59%) **[repo]**. Those numbers are fiction until calibrated. The first five uploads exist partly to calibrate them.

### 2.3 The first 30 seconds
- **The cliff.** Practitioner numbers say a typical opening loses 20–35% by 0:30 ([vidIQ](https://vidiq.com/blog/post/increase-audience-retention-youtube/)).
- **The intro is a promise check, not a teaser.** The viewer confirms the video is the one the thumbnail sold ([overseeros](https://www.overseeros.com/blog/youtube-first-30-seconds-audit)).
- **Our scripts.** ep02 opens on a dated scene. That is good radio, but the *thumbnail promise* (unlimited first class for life, then cancelled) arrives at about 0:25–0:35. That's fine. The automated script's actual hook ("why does the bank budget for rewards that will never be paid out?") arrives around 0:45–0:55 after a lie-flat-seat vignette and a definition. Too late.

### 2.4 Cadence vs quality
- **Slow wins for topic-driven channels.** Your own data [repo, REFERENCE_CHANNELS §0]: LEMMiNO, Mustard and Historia Civilis are slow and huge. Kings and Generals (~15 a month) and Moconomy (~26 a month, 5K median on 1.29M subs) are the cautionary tale.
- **The 2026 policy makes cadence a monetization risk, not just a quality one** (§4).
- **Recommendation:** 2 flagships a month in year one, rising to 3–4 only if quality metrics hold. Add Shorts and community posts on top; they're cheap and don't count as "mass-produced long-form".

### 2.5 Series and franchise formats
- **YouTube's own advice:** build content series, playlists and end screens ([YouTube Help 16533387](https://support.google.com/youtube/answer/16533387)).
- **The winners have one:** Modern MBA's "THE ECONOMICS OF" lock-up, Company Man's "What Happened?", Casual Economics' "in 12 Minutes" (16.2× outlier) [repo]. HOUSE_CRAFT §1.2 proposes the "Line Item" franchise (one highlighted line per episode). **It's the right idea, and nothing in the platform enforces it.**

### 2.6 Shorts → long-form
- **The ranking systems are now separate.** A viral Short no longer pulls viewers to long-form automatically, and a bad Short no longer hurts long-form ([DataSlayer](https://www.dataslayer.ai/blog/youtube-algorithm-2025-how-to-get-your-videos-recommended), [AIR](https://air.io/en/audience-growth/do-youtube-shorts-help-your-long-form-videos-grow-data-from-18000-channels)).
- **Correlational data:** business channels that also post Shorts have ~39% more subscribers (AIR, 18k channels). Causality is unclear.
- **Operator view [judgement]:** Shorts are a cheap *test bench* for hooks and topics and a modest subscriber source. They are not a growth engine for 15-minute documentaries. Build them because they're nearly free from our assets (the diagram states are made for vertical), not because they'll carry the channel. Link each one with the Related Video setting, since Shorts can't carry end screens ([vidIQ](https://vidiq.com/blog/post/youtube-playlists/)).

### 2.7 Community posts, end screens, playlists
- **Measured value is low but real.** End-screen CTR is often tiny, and silent end screens underperform verbal handoffs ([gyre](https://gyre.pro/blog/how-to-create-high-converting-youtube-end-screens-tips-and-examples)).
- **The useful bit for us:** the *script* should end by handing off to a specific next episode, in a series playlist. Our scripts end on a reflective line and nothing else **[repo]**.
- **Community posts:** the cheapest way to pre-test two candidate topics with real subscribers (polls). Free.

### 2.8 The living-room shift (underrated for us)
- **YouTube is the #1 platform on US TV screens:** 15.8% of all TV viewing per Nielsen's Gauge, record high ([Tubefilter](https://www.tubefilter.com/2026/10/22/nielsen-the-gauge-youtube-record-watch-time-share-us-tv/)). Viewers aged 50+ are growing fastest.
- **Who that suits:** calm, long, documentary narration on a big screen is exactly what Patrick Boyle (35 min median) and Modern MBA (38.7 min) feed. It's also high-RPM inventory.
- **Implications for us:**
  - our type sizes are fine;
  - 9–10 minute flagships under-serve this audience;
  - burned-in captions on top of diagrams look worse on a TV (Critic A already flagged them).

---

## 3. Blunt verdict on the visual outputs

I looked at `out/ep01/v7_sheet.jpg`, `out/ep01/v8_sheet.jpg`, `out/ep02/forever_scale_sheet.jpg`, `out/ep01/thumbnail.png`, `out/ep01/thumbnail_v8.png`, `deliverables/v16/thumbnail_routes_sheet.jpg` and `out/quality_reset/thumbnails_new.jpg` **[seen]**.

### 3.1 The video (v8): would it hold a viewer against Modern MBA?
**For the first two minutes, yes. Across 8.5 minutes, not reliably.**

What's working:
- **v8 vs v7 is a real leap.** v7 was beige paper cards, raw filing crops cut off mid-word, and investor-slide blues: a collage. v8 is one designed set (ink navy, one burnt-orange accent, cream type). Frame for frame it looks more *designed* than Modern MBA, which is mostly stock B-roll plus simple P&L charts.
- **Hero numbers land:** $40M a day, $28,000 a minute, −97%, $6.8B.
- **The document quotes with highlighter** read as journalism, not slop.
- **The Money Pipe idea is right.**

What loses viewers, from the contact sheet:
1. **The move set is too small and too visible.** Over 85 beats I count about five moves on rotation: orange hero number, navy doc-quote with page thumbnail, Money Pipe, lamplit AI plate, polaroid photo. By minute 4 the viewer can predict the next cut. Critic A said the same ("orange hero number, document quote, pipe, AI plate, repeat") **[repo: critic_v8.md]**. Modern MBA gets away with simpler visuals because its *real footage of the actual industry* is endlessly varied. Ours is endlessly the same five templates.
2. **Doc-quote fatigue.** In the 3:20–5:30 legal stretch, roughly every other beat is a navy card with a serif quote and a small page. That's the stretch where both critics predicted the exit.
3. **The lamplight AI plates are the weakest frames.** These are the man at the desk, the bar, the bedroom, the office window (s06, s31, s32, s44, s55, s71, s72). They are competent and generic: the warm-lamp, teal-night palette every AI-slop channel now uses. They signal "AI channel" to exactly the viewers we want, and they illustrate nothing the narration says. **Cut them by 70%.** Replace them with real archive, real footage, or the diagram.
4. **The Money Pipe is too thin for a phone or a TV across the room.** Hairline cream strokes and small tracked caps; by S6–S9 there are a dozen labelled elements. Compare the Forever Scale, below.
5. **Burned-in word-by-word captions at the bottom** compete with every graphic. Modern MBA and WSJ don't burn captions into long-form. Ship SRT and turn the burn-in off for long-form.

**The Forever Scale (ep02) is the best visual thing in this repo.** It's a physical metaphor (a balance) that a child understands. It carries big numbers, the weight tips as the money tips, and it has one accent. It reads at a glance and it's ownable. If Line Item has a signature, this is it: *every episode gets one physical machine that the story loads, tips and breaks.* It's also the perfect Shorts asset and the perfect thumbnail generator.

**On the ep02 sheet itself:** S5–S7 already carry 6–8 labels plus a crowded right pan. Enforce the existing ≤7-words-on-screen budget harder, and promote the one number per state to a larger size.

### 3.2 Thumbnails: would they win the click? **No.**
| Thumbnail | Verdict |
|---|---|
| `thumbnail_v8.png` (plane, paper strip "MPH has **full discretion** to change … the value of these awards") | **Loses.** 14 words, jargon ("MPH"), an ellipsis, and a stock plane with no tension. At 168 px only "full discretion" reads, and it means nothing to a cold viewer. It's a slide, not a thumbnail. |
| `thumbnail.png` ($22B vs $11.5B, lamplit card) | **The best of the set and still a C.** The comparison is a real hook (part worth more than the whole). But it carries 7 words plus two figures, labels in caps, and a generic AI desk. A Modern MBA or WSJ thumbnail has one object and ≤3 words. |
| v16 routes ($22B COLLATERAL / THE MILES / PAWNED / WHO OWNS THIS?) | "PAWNED" over a real parked jet at dusk is the only one with emotion and an object. Bold outlined Montserrat-style caps is the 2021 MagnatesMedia look the research itself flags as dated. "THE MILES" and "WHO OWNS THIS?" carry no information. |
| Engraved Ledger set ("The run", "Bankers' bluff", "Cooke fell", "Sold to zero") | **The most distinctive and the most brandable.** It's also wrong for the channel the video became: the video is navy and orange, the thumbnail cream and red. Two-word labels with no tension ("Cooke fell": who is Cooke?) assume a viewer who already cares. |

**What would win [judgement]:**
- **One mass-familiar object** the viewer owns or has touched: a United MileagePlus card, an AAirpass gold card, a Costco receipt.
- **One impossible fact about it**, in ≤4 words, in sentence case, in the house accent. Examples:
  - a frequent-flyer card in a padlock, with "worth more than United";
  - a gold card on a velvet tray, with "cancelled. no refund.";
  - a ticket for the AAirpass episode, with a "∞" crossed out.
- **Optionally the signature machine** (the scale tipping) as a recurring franchise element in the corner, so the feed learns the channel the way it learns Modern MBA's "THE ECONOMICS OF".
- **Lock one thumbnail grammar** and keep it for ten uploads.

---

## 4. Monetization policy and demonetization risk

### 4.1 What the rules actually are (2025–2026)
- **July 2025:** "repetitious content" was renamed **inauthentic content**. It covers mass-produced, template-like videos with little variation, and enforcement can remove monetization from the *whole channel* ([SEJ](https://www.searchenginejournal.com/youtube-targets-mass-produced-content-in-monetization-update/550337/), [TechRepublic](https://techrepublic.com/article/news-youtube-ai-video-monetization-rules)).
- **July 16, 2026 clarification:** three non-monetizable categories ([TechCrunch](https://techcrunch.com/2026/07/20/youtube-clarifies-policies-around-ai-slop-and-upsetting-videos/), [Tubefilter](https://www.tubefilter.com/2026/07/13/youtube-inauthentic-content-monetization-policy-update/), [WinBuzzer](https://winbuzzer.com/2026/07/23/youtube-draws-three-monetization-lines-around-ai-slop-xcxwbn/), [Metricool](https://metricool.com/youtube-ai-content-rules-monetization/)):
  1. generic or repetitive content;
  2. unsatisfying or off-putting content;
  3. **AI personas presenting as human experts giving advice on sensitive topics, finance included.**

  Review is channel-level, with about 21 days to appeal. AI use alone does not disqualify a channel.
- **What was actually enforced:**
  - January 2026: 16 large channels (35M subs combined) terminated or wiped for mass production, not for using AI ([TNW](https://thenextweb.com/news/youtube-ai-slop-crackdown-faceless-creators-collateral-damage), [letsdatascience](https://letsdatascience.com/news/youtube-cracks-down-on-faceless-creators-monetization-e3bb5892)).
  - November 2026: anecdotal reports of further faceless and AI demonetizations ([revid](https://www.revid.ai/youtube-ai-monetization-policy)).
  - Collateral damage to legitimate faceless creators is alleged, not confirmed ([WebProNews](https://www.webpronews.com/youtubes-war-on-ai-slop-collides-with-faceless-creators-who-built-the-platform-first/)).
- **AI disclosure:**
  - Required for *realistic* altered or synthetic content: people, places or events a viewer could mistake for real ([YouTube Help 14328491](https://support.google.com/youtube/answer/14328491)).
  - 2026 changes: labels are now more prominent (under the player), and YouTube auto-applies a label when it detects undisclosed significant AI ([YouTube blog](https://blog.youtube/news-and-events/improving-ai-labels-viewers-creators/), [KTVU](https://www.ktvu.com/news/youtube-ai-content-labels-auto-detection-2026)).
  - Disclosure itself reportedly doesn't reduce reach.
  - Whether a synthetic narrator alone requires the label is not explicit. My reading: a clearly narrated documentary voice reading a script is not a "realistic depiction" of a real person, but a cloned *real* voice would be.

### 4.2 Our risk assessment
| Risk | Level | Why | Fix |
|---|---|---|---|
| **Fictional expert persona** | **HIGH. Fix now.** | `fixtures/channel_business.json` gives the narrator a biography: *"A former credit analyst who spent eight years reading other people's annual reports at 2 a.m."*; the ep01 story bible does too **[repo]**. That's the textbook July 2026 category 3 case: an AI persona posing as a human finance expert. Scripts also say "the record I've seen", which implies a human researcher. | Delete the biography from every bible and prompt. Keep a *voice direction* ("calm, dry, amused"), never credentials. The channel's "About" text should say what we are: an independent documentary studio that reads filings and court records, with AI-assisted production. Never give advice; the EAR_RULES already require "a description not advice". |
| **Template sameness across uploads** | **MEDIUM-HIGH** | Same five visual moves, same structure, same ~9.5-min length every time, same voice. That is the "little variation between videos" pattern. The risk grows with cadence. | Vary the format inside the franchise (§7.4): different lengths, different signature machines, different openers. Cap at 2–4 flagships a month. Reserve AI plates for ≤10% of runtime. |
| **Realistic AI imagery** | **MEDIUM** | Lamplit plates of anonymous people in offices are borderline "realistic". They also look like slop. | Cut most of them. Tick the disclosure whenever one stays. Never generate real people, brands or events (already a rule). |
| **Reused content** | **LOW** | Every document and archive asset is transformed: highlighted, analysed, ledgered. | Keep it. |
| **Synthetic narration** | **LOW-MEDIUM** | Allowed. The risk comes from *combining* AI voice + AI images + template + cadence. | A human narrator for flagships removes most of the residual risk and raises trust and retention. Fish/ElevenLabs stays for Shorts and dubs. Owner's call (cost: a freelance narrator at roughly $100–300 per 15 min [judgement]). |
| **Advertiser-unfriendly topics** | **LOW** | Fraud, bankruptcy and collapse are fine without graphic content. | Normal care. |

**What makes us clearly original, and what a reviewer would see:**
- primary documents on screen;
- original analysis (our arithmetic, our diagrams);
- a named, recurring franchise;
- a visible sources list with links;
- different formats across uploads;
- a slow, deliberate cadence;
- *a companion page per episode* (§8, bold idea 1).

That last one is the strongest originality evidence a faceless channel can show.

**Overall risk with the fixes:** low. **Without them, at 8+ uploads a month:** meaningful, and channel-wide.

---

## 5. Competitors, gaps and how to find proven demand for free

### 5.1 Who wins and why
- **Modern MBA** (~800–844K subs, ~2.5 a month, 38 min) wins with unit economics of places everyone has stood inside ([creatordb](https://creatordb.app/creatorstats/modernmba/); [repo, REFERENCE_CHANNELS]).
- **WSJ The Economics Of** wins with brand trust and iconic objects.
- **MagnatesMedia** and **FINAiUS** win with people, power and secrets at 30–50 min.
- **Patrick Boyle** wins with persona: views are flat and high because people come for him.
- **How Money Works** wins with cadence plus personal-finance hooks.
- **Company Man** has the "What Happened?" franchise.
- **Coffeezilla-style investigations** win on timeliness and villains.
- **Outlier mechanics:** small channels break out with one *famous name + specific moment + secret* package: The Money Story (10M in 6 days), MegaloMedia (55.9×).

### 5.2 Gaps nobody fills well [judgement]
1. **The primary document as the story.** Everybody *cites* filings. Nobody makes *the clause* the protagonist: ep02's "paragraph twelve", "if American determines", Amex's 96% assumption, a first-day bankruptcy declaration. This is our lane, and it is literally our name.
2. **The contract you hold.** Loyalty terms, card agreements, gift cards, BNPL, airline contracts of carriage, gym contracts. The viewer's stake is built in: "you signed this". Mass-familiar, evergreen, high-RPM (credit-card sponsors and advertisers).
3. **Bankruptcy first-day declarations.** Every big Chapter 11 opens with a sworn, first-person narrative of how the company died, written by its own officer. It's public, free and narrative, and almost nobody on YouTube reads them. This is a franchise ("The Declaration").
4. **Timely filings explained in 72 hours.** An 8-K, a going-concern warning, a bankruptcy. The big documentary channels take weeks; news channels don't read the document. A fast, accurate, document-first piece is a gap, and the fact gate makes it safe.
5. **Data-honest finance.** Viewers are drowning in confident AI finance slop. A visible "how we know" layer (sources, our arithmetic, a companion page) is a differentiator, not a footnote.

### 5.3 A topic-demand engine without paid tools
Build it as a scored pipeline, not a doc. The signals, all free:

| Signal | How | Host needed |
|---|---|---|
| **Outlier videos on competitor channels** | Use the public `/videos` pages the research already read by hand, or the YouTube Data API (the free key was declined; ask again: it's the single most valuable free key). Compute views ÷ the median of the last 30 videos, keep anything over 3×, cluster by *topic + formula*, and flag topics that broke out on 2+ channels. | youtube.com or googleapis.com |
| **Search-suggest demand** | YouTube and Google autocomplete for "why does [brand]", "how does [brand] make money", "what happened to [brand]". The count and depth of completions is a demand proxy. | suggestqueries.google.com |
| **Google Trends** | 5-year interest and a rising-queries list per candidate brand ([guide](https://www.socialmediaexaminer.com/youtube-research-tab-how-to-find-youtube-content-ideas/)) | trends.google.com |
| **Reddit and forum pain** | r/personalfinance, r/churning, r/awardtravel, r/wallstreetbets, r/business: threads with high comments about a company or a contract change | reddit.com (blocked here; works on the owner's machine) |
| **Filing triggers (proprietary)** | EDGAR full-text search for "substantial doubt", "going concern", "material weakness", "we may not be able to continue", "breakage", "full discretion", "change of control". Plus new Chapter 11 filings. Each hit is a candidate with a primary document attached. | efts.sec.gov, www.sec.gov (already allowed) |
| **News salience** | GDELT or Google News volume for the entity over 30 days | api.gdeltproject.org |
| **Comment mining** | The top comments on competitor outliers: "do one on X" | YouTube API |

**Score formula** [judgement; calibrate later]:

`demand (search + trends + outlier evidence) × familiarity (does a 50-year-old on a TV know the brand?) × document strength (a primary doc with a quotable line) × protagonist (named person or institution with stakes) × freshness (the saturation check) × RPM tier`

Then run a packaging test: **only topics that yield 3 strong title and thumbnail pairs survive.** OWNER_ACTIONS D4 (1of10, $19–29/mo) is the paid shortcut. It's worth one month once publishing starts.

---

## 6. Economics

**Revenue side:**
- **RPM for business and finance documentary:** a realistic working band of $8–20, US-heavy toward the top ([vidIQ](https://www.vidiq.com/blog/post/most-profitable-youtube-niches), [OutlierKit](https://outlierkit.com/resources/youtube-rpm-benchmarks/), [1of10](https://www.1of10.com/blog/youtube-cpm-rpm-by-niche/)). Credit-card and rewards topics run higher.
- **Mid-rolls need 8 min or more** ([YouTube Help 6175006](https://support.google.com/youtube/answer/6175006)).
- **Sponsorship:** finance integrations quote $40–80 CPM (independent estimate) up to $50–200 (agency marketing) ([OutlierKit](https://outlierkit.com/resources/youtube-sponsorship-rates/), [creatorsagency](https://creatorsagency.co/blog/youtube-sponsorship-rates-finance-creators-2026)). Modern MBA's estimated $6–13K per sponsored video is consistent with that ([SponsorRadar](https://sponsorradar.com/channels/modernmba)). Sponsors price on *average views*, so consistency matters more than one viral hit.

**Cost side [repo + judgement]:**

| Item | Today | Recommended |
|---|---|---|
| Script (angle, research, drafts, judges, fact gate) | $1.27 (starved) | **$15–30.** It's the highest-ROI dollar in the business. |
| Images and video generation | $2.50–4.70 | $1–2 (fewer AI plates) |
| Voice | $0.02–0.15 TTS | Same, or $100–300 for a human narrator on flagships |
| Music | generated (0 cash, months of code) | Epidemic Pro, $17/mo |
| Stock and B-roll | $0–6 | $5–25 (Storyblocks plus one hero clip) |
| Packaging (3 packages, rendered) | <$1 | $3–5 |
| **Owner and editor review time** | unmeasured | the real cost: budget 3–6 h per flagship |
| **Cash per flagship** | ~$5–12 | **$40–80** (or $150–350 with a human narrator) |

**Expected value per flagship:**
- **Year one, conservative, before a subscriber base:** a 12–16 min video at a $12 RPM.
  - median case: 10–30K views ≈ $120–360;
  - good case: 100K ≈ $1,200;
  - outlier: 1M ≈ $12,000, plus sponsor eligibility.
- **The shape of it:** the distribution is all tail. Spending $80 instead of $10 is irrelevant to cost and decisive for the odds of a tail event. **Stop optimizing cost per video; optimize the odds of an outlier per idea.**
- **Breakeven on subscriptions** (~$57–90/mo) is one decent video a month.

---

## 7. Script writing: why the automated scripts are weak and how to make them great

### 7.1 Diagnosis: the automated script (`examples/pipeline_runs/how_cash_payers_fund_card_rewards/final.txt`) [repo]
1. **No protagonist, no want, no clock.** "The seat folds flat… nobody paid cash for any of it." It's an atmosphere, not a person in trouble. Jamie Dimon appears in paragraph 6 explaining accounting timing; he wants nothing and risks nothing.
2. **The hook is an accounting ratio.** "Ninety-six percent" is the reveal *before* the viewer has any reason to care about breakage.
3. **Hedge saturation.** "One honest caveat belongs here", "Fairness to the evidence matters here", "The sliver is small", "a forecast is a softer thing than a forfeit", "the record I have seen doesn't say". The ep02 lesson was *one* honesty clause; this has five. The fact gate's anxiety leaked into the voice.
4. **Essay cadence.** Paragraphs open on abstractions ("None of this makes the grocery-line story wrong."). Turns are argued, not dramatized.
5. **Answers the question it set, and nothing escalates.** There's no midpoint reversal; the CFPB complaints section is a list.
6. **No ending hand-off,** and no line a viewer would repeat to a friend.

**The ep02 hand-made script works** because it has:
- a man at a counter with a letter;
- a price with ninety-three cents in it;
- a villain who is also reasonable (American reading the contract);
- a ticking cost ($1M a year each);
- a single document line as the twist ("*if American determines*. Not a judge… American.");
- comic relief (Bag Rothstein);
- a mirror ending that implicates the viewer ("That one doesn't need a letter").

**That is the bar.** The pipeline doesn't reach it because:
- **(a) The bar it must clear is a "generic, chronological" baseline.** Beating a strawman by 8:0 is easy and teaches nothing. Every ep02 draft beat it 8:0, including drafts that lost to each other.
- **(b) Its budget is $1.27 on cheap judge tiers.**
- **(c) It drafts before it has a promise.** Packaging comes after.
- **(d) There is no structural blueprint for suspense,** only rules about sentences.
- **(e) The judges are uncalibrated LLMs** predicting retention.

### 7.2 The narrative system to build (the "story engine" spec)
Put this into `studio/script_engine` as stages with artefacts and hard gates, not as more prompt prose.

1. **The promise first.**
   - **Input:** the winning package (title + thumbnail) from the demand engine.
   - **Output:** a one-sentence *promise* ("You'll see how American took back a lifetime of free flights with one sentence") and the *payoff line* the ending must deliver.
   - **Gate:** the cold open must make the promise concrete by 0:20 and restate it as a question by 0:30.
2. **A hook tournament, not one hook.** Write 10 openings (≤90 words each) from 5 archetypes:
   - *in medias res* (a person, a place, a clock);
   - *the impossible number* (part worth more than the whole);
   - *the document line* ("Paragraph twelve says…");
   - *the you-are-involved* ("If you have miles, you signed this");
   - *the ending first* (show the wreck, then rewind).

   Judge them on a single criterion, the promise check: does it deliver the thumbnail in 20 s and open a question you can't leave? Keep the top two for full drafts. ep02's `open_test.py` did this by hand **[repo]**. Promote it into the pipeline.
3. **A retention map before prose.** The beat sheet becomes a timeline with mandatory fields per minute:
   - the **open loops** (question opened, where it closes; at most 2 open at once; each closed within ~4 min, and a new one opened *before* the old one closes: the "Ira Glass bait" chain);
   - the **stakes ladder** (one swipe → one company → an industry → your wallet);
   - the **re-hooks** at ~2:30, ~5:00 and ~8:00 (a turn, a reveal, or a "but then");
   - a **midpoint reversal** at 45–55% that changes what the viewer thought the story was about;
   - a **"dark moment"** (the protagonist's position at its worst) at 70–80%;
   - the **payoff** delivering the promise;
   - a **button line** (a callback to the opening image, changed);
   - the **hand-off** to the next episode.

   Code checks the map: loop count, distances, a turn every ≤60 s. Then the author writes prose *to the map*.
4. **Suspense over surprise (Hitchcock's bomb).** For each reveal, the map asks whether the viewer should know the danger *before* the character does. ep01's "United could kill the program tomorrow" belongs before the cage, not after. Encode it as a `suspense_setup` field per reveal: setup beat id, then payoff beat id.
5. **A cast with wants.** A `cast` artefact: protagonist, antagonist (it can be an institution or a clause), and a witness (a regulator, a judge, a journalist, the viewer). Each gets a want, a fear, and *a line of dialogue from the documents*. **Gate:** the protagonist appears in the first 30 s and in at least four acts.
6. **Specificity quota.** Per minute: at least one concrete sensory or human detail (the 93 cents, the check-in counter, the letter) and at most three figures. This is already partly in EAR_RULES; make it a measured lint.
7. **One honesty clause, placed for drama.** Hard cap of 2 hedging constructions per script, counted by lint ("caveat", "fairness", "the record I've seen", "it's worth noting", "to be clear"). Trust comes from the companion page and the on-screen sources, not from narration apologizing.
8. **Humour budget.** One to three deadpan lines per script (the Bag Rothstein line is the house style). A dedicated punch-up pass that may *only* add or replace up to three lines, judged head-to-head.
9. **The ending.** It must:
   - answer the title in one line;
   - flip the opening image;
   - leave a portable insight ("The price is what you pay up front. The value is whatever the way out allows.");
   - hand off to a named next video.
10. **A better bar for the A/B.**
    - Replace "beat the generic baseline" with **"beat the gold set"**: the owner-approved best scripts (ep02 final now, and future winners). A new draft must at least *tie* the house champion on hook and watch-to-end, and beat the generic baseline by the margin.
    - Add a **cold-viewer judge** that sees only the title and thumbnail plus the first 60 s and answers: "Did this deliver what the thumbnail promised? Would you stay?"
    - Add a **comment judge**: "What would the top comment be?" If it's "boring" or "AI voice", fail it.
11. **Spend where it matters.**
    - Default script budget $15–30.
    - The best available author model at high effort.
    - Four judge families at medium effort.
    - `--polish 2`.
    - The cheap tiers in `run_models.json` are a false economy.
12. **Calibrate on reality.** After each upload, pull the real retention curve (§8, gap 2), align it to script paragraphs by word timestamps (we already have them), and store `(paragraph features → retention slope)`. After 10 videos, re-weight the judges and the lint thresholds from real drops. This turns the writers' room into a learning system nobody else has.
13. **Length by format, not one number.** EAR_RULES hard-codes 1,350–1,550 words (~9–10 min) **[repo]**.
    - Case files: 12–16 min (1,900–2,500 words).
    - The Declaration and person stories: 18–30 min.
    - Timely filings: 8–10 min.
    - Earn it with scenes and cast, not mechanism.
14. **Delete the committee engine** (`engine.py`, 1,195 lines; it lost 0–3 twice) after porting its two good ideas: the cold-open tournament and the bored-viewer panel.

---

## 8. Platform audit as a creator

### 8.1 What's missing end to end (in priority order)
1. **An analytics feedback loop** (YouTube Analytics and Reporting API, owner OAuth, `yt-analytics.readonly`). It would pull:
   - the retention curve: `elapsedVideoTimeRatio`, `audienceWatchRatio`, `relativeRetentionPerformance`;
   - impressions and CTR: `videoThumbnailImpressions`, `videoThumbnailImpressionsClickRate`;
   - traffic sources and the Test & Compare outcome.

   It would then write a per-video post-mortem that maps drops to script paragraphs and shots ([metrics reference](https://developers.google.com/youtube/analytics/metrics)). **Without this, every craft rule in the repo is unfalsifiable.**
2. **Packaging-first ideation wired into the script path.** Demand → 20 packages → critic → 3 test packages → promise → script. The modules exist; they're not in the critical path.
3. **The topic-demand engine** (§5.3).
4. **A publishing kit generated per episode:**
   - the title set (3 for Test & Compare) and 3 rendered thumbnails;
   - chapters from the beat map (timestamps exist);
   - a description with a first-150-characters hook, the sources list (we have the ledger and facts), and links to the companion page and the playlist;
   - tags;
   - pinned-comment text;
   - an end-screen target plus the verbal hand-off line;
   - the playlist assignment;
   - the AI-disclosure decision with its reason;
   - the made-for-kids flag;
   - the SRT;
   - a community-post teaser and a poll for the next topic.

   Everything except the upload click can be generated. Publishing stays manual (OWNER_ACTIONS C1), which is right.
5. **A Shorts derivative pipeline.** Three to five per flagship:
   - one diagram state sequence (the Forever Scale tipping in 40 s, in vertical);
   - the best document-line reveal;
   - the hook rewritten for vertical.

   Each links to the long-form with the Related Video setting. It doubles as a hook test bench: the Short with the best swipe-away rate tells you which angle to lead with.
6. **A channel bible v2 (identity lock):**
   - pick **one** identity: the Stage (navy, orange) with signature machines;
   - retire Engraved Ledger and Lamplight for this channel (keep them in the style library for other properties);
   - remove the fictional persona (§4.2);
   - write the editorial charter: what we cover, what we never do, how we source.
7. **Series and franchise design** (§10, bold idea 2): 3–4 named series with fixed thumbnail lock-ups and length bands.
8. **The companion page** per episode (§10, bold idea 1).
9. **Owner-facing review UX.** A single per-episode review page: package options, the script with its retention map, the contact sheet, and the QC and fact-gate status, with approve and reject buttons. The morning reports and OWNER_ACTIONS (893 and 300+ lines with stacked updates) are currently the interface, and they're unreadable.

### 8.2 Overbuilt relative to value
| Area | Size | Why it's overbuilt | Do |
|---|---|---|---|
| LoRA training (`studio/lora`, LORA_* docs) | ~1.1k lines and 3 long docs | ILLUSTRATION_STYLE itself concludes a LoRA adds little "now, and maybe never"; we want *fewer* AI plates | Freeze. |
| Committee script engine (`engine.py`) | 1.2k lines | Lost 0–3 twice | Port its two ideas, then delete. |
| Generative music system (`studio/score`, `music.py`) | ~3.3k lines | Epidemic Pro is $17/mo and Content-ID safe; a generated score is a maintenance burden and a copyright-claim risk | Keep the cue placement and ducking. Buy the music. |
| Sourcing adapters waiting on keys (NARA, Europeana, DVIDS, Storyblocks relay, brokered MCP) | a large share of ~5k lines | Built before the first publish; most are unkeyed | Freeze new adapters until a video needs one. |
| Multiple brand identities and brand boards | several | Identity churn is the problem, not the lack of options | Lock one. |
| Docs sprawl | MORNING_REPORT (893 lines), OWNER_ACTIONS (layered updates), 20+ research docs | The owner can't find the decision | One `STATUS.md` (≤1 page) and one `DECISIONS.md`. Archive the rest. |
| The hand-written episode (`make_v8.py`, 955 lines) | | Not overbuilt, *mis-located*: it's what the platform should generate | v8_platform_issues.md already maps each hand decision to a stage. Do that before any new visual feature. |

### 8.3 Code efficiency notes (light pass)
- **The architecture is sound:** deterministic render from one JSON plan, word-anchored timing, checkpointed resumable stages, cost ledger, record and replay cassettes. Keep it.
- **The main inefficiency is strategic, not computational.** The parallel effort runs into visuals (renderer 12.7k lines, Stage, motion, diagrams, plate depth) while ideation, packaging and distribution are near zero. Rebalance the next month of engineering toward §8.1 items 1–5.
- **Budget starvation hurts quality.** OpenRouter balance exhaustion caused 402s, five resumes and cheaper models in the only acceptance run **[repo]**. Set a funded, standing per-episode budget (e.g. $40) with a hard cap, instead of running every stage on fumes.
- **QC coverage is strong for visuals** (cut_qc 1.2k lines, layout rules, motion checks) and **absent for packaging and retention** (no check that the first 20 s pays the thumbnail). Add the "promise check" and "loop map" gates (§7.2).

---

## 9. The 10 biggest strategic gaps (ranked by impact on views and revenue)

1. **Nothing is published, so nothing is learned.** Zero real CTR or retention. Every rule is a guess. *Fix:* publish ep02 (AAirpass, the strongest script) and ep01 within 3 weeks.
2. **No analytics feedback loop.** Can't calibrate the judges, the lint, the length or the packaging. *Fix:* owner OAuth on YouTube Analytics and Reporting, plus an automatic post-mortem that maps retention to script paragraphs.
3. **Packaging isn't first and isn't good.** Current thumbnails would lose the click. Title and thumbnail aren't generated before the script or tested. *Fix:* packaging-first in the critical path; 3 packages per video in Test & Compare; one thumbnail grammar.
4. **Automated scripts lack story architecture,** and are benchmarked against a strawman on a $1 budget. *Fix:* the story engine (§7.2): promise, hook tournament, retention map, cast, the gold-set bar, $15–30 budget.
5. **No demand engine.** Topics come from intuition plus a saturation check. *Fix:* §5.3, including the proprietary EDGAR-trigger feed, and ask again for the free YouTube Data API key.
6. **Identity churn and no franchise.** Four looks in a week; no lock-up the feed can learn. *Fix:* lock Stage plus signature machines plus the "Line Item" lock-up for 10 uploads.
7. **The fictional finance-expert persona.** A direct July 2026 policy hit waiting to happen, and it stacks with AI voice and template risk. *Fix:* remove it today; publish an honest About page and editorial charter.
8. **Format length is one size (9–10 min).** It leaves mid-roll inventory, TV-screen viewers and depth on the table against 13–40 min competitors. *Fix:* length bands by series.
9. **No distribution layer.** No Shorts, community posts, chapters, playlists, end-screen hand-offs or description SEO. *Fix:* the publishing kit plus the Shorts derivative pipeline.
10. **The visual move set is too small and leans on generic AI plates.** It's predictable by minute 4 and signals "AI channel". *Fix:* signature machine plus real footage and archive; AI plates ≤10% of runtime; drop burned-in captions on long-form; widen the scene vocabulary (maps, timelines with real photos, on-location B-roll, reenacted document handling).

---

## 10. The three boldest ideas

### Bold idea 1: "Every episode reveals a line nobody read," plus the companion page as the moat
- **What it is.** Make the proprietary data angle the product. Each episode is built on one primary-document line found by our EDGAR, court and FRED engine: a going-concern note, a breakage assumption, a "full discretion" clause, a first-day declaration.
- **The companion page.** Ship each episode with a page (an artifact or a static site) that includes:
  - the actual document with the line highlighted;
  - the diagram, interactive and steppable through its states;
  - our arithmetic, shown;
  - every source linked;
  - a "check your own card or program" tool where it applies (e.g. paste your airline and see its terms' discretion clause).
- **Why it wins:**
  1. It's the strongest "original, not mass-produced" evidence possible, in a policy era that rewards it.
  2. It earns backlinks, search traffic and newsletter sign-ups, which become sponsor leverage, *off* YouTube's algorithm.
  3. It compounds: the clause database becomes a searchable "Line Item Index" of corporate fine print that journalists cite.
- **Cost:** mostly reuse. The facts, claims, diagram spec and ledger already exist as JSON.

### Bold idea 2: Signature machines as the franchise (the Forever Scale idea, made the channel's identity)
- **What it is.** Every episode gets one physical machine the story loads, tips and breaks: the scale, the pipe, the reservoir, the vault, the hourglass. That's Historia Civilis's squares applied to finance. It's how the viewer learns to "read" Line Item.
- **Four named series that run on it:**
  - **The Fine Print:** a contract that broke a company or its customers. AAirpass, gift-card breakage, airline contracts of carriage. 12–16 min.
  - **The Declaration:** a Chapter 11 first-day declaration read as a confession. 18–30 min, high-RPM, a big-screen viewing format.
  - **Collateral:** what companies borrow against: miles, music catalogues, royalties, slots, IP. ep01 lives here.
  - **72 Hours:** a fast, document-first breakdown of a fresh filing. 8–10 min, timely outlier odds.
- **Shared elements:**
  - a fixed thumbnail lock-up per series;
  - the machine always visible in a corner of the thumbnail;
  - the machine's states cut into vertical Shorts automatically.

### Bold idea 3: Native multi-language renders, not dubs
- **Why we can do it.** We own every word, every on-screen string and a deterministic renderer. So we can re-render the *whole video* (narration, on-screen labels, the diagram's words, thumbnails, the companion page) natively in Spanish, Portuguese, German and Japanese.
- **The evidence it's worth doing.** YouTube's multi-language audio tracks put about 25% of watch time from other-language viewers for creators who use them ([YouTube blog](https://blog.youtube/creator-and-artist-stories/youtube-auto-dubbing-explained/), [Metricool](https://metricool.com/youtube-multi-language-audio/)).
- **Why it beats auto-dubbing.** Auto-dubbing leaves English graphics on screen; ours wouldn't. A competitor with a human editor would pay a localization studio thousands per video.
- **Where to start:**
  - German and Japanese: high-RPM markets with thin supply of document-led finance documentaries;
  - Spanish and Portuguese: volume.
- **How to ship:** as audio tracks first (one channel, a policy-safe route); localized thumbnails and titles by YouTube's per-language metadata.
- **Gate:** the fact gate's claims must survive translation. Add a back-translation check.

*(Honourable mentions: a human narrator for flagships; a weekly newsletter built from the companion pages; and "live" episodes timed to earnings calls.)*

---

## 11. The next 90 days

**Principle:** ship, measure and learn first; build second. Engineering follows the data.

### Days 0–14: ship two, fix the risks
- **Policy (day 1):**
  - remove the fictional analyst persona from every bible and prompt;
  - write the About page and editorial charter (independent documentary studio; AI-assisted production; sources on every video; no advice);
  - decide the narrator: human for flagships (recommended) or a disclosed synthetic voice.
- **Identity:** lock Stage plus signature machines. Retire the other looks for this channel.
- **Ep02 (AAirpass):**
  - it's the strongest script; extend it to 12–14 min with the hook tournament and a retention map;
  - build it on the Forever Scale;
  - cut the AI plates to ≤10% of runtime;
  - no burned-in captions;
  - three packages (e.g. "He Bought Unlimited First Class for Life. Then American Took It Back." / "The $250,000 Ticket That Never Expired" / "American Airlines vs. the Man Who Flew Too Much"), each with a single-object thumbnail.
- **Ep01:** re-cut v8 to its strongest 10–12 min (merge the legal stretch into one machine sequence; one comparison graphic for the copycats). Repackage around "collateral".
- **Owner actions:** Epidemic Pro ($17); YouTube Analytics OAuth; ask again for the free YouTube Data API key; set a standing script budget (e.g. $40 per episode, hard cap).
- **Publish both,** two weeks apart. Run Test & Compare on both.

### Days 15–45: close the loop, put packaging first
- **Build the analytics post-mortem.** Retention mapped to script paragraphs and shots, CTR, traffic sources, Test & Compare winner. A human-readable one-pager per video.
- **Build the demand engine v1:** competitor outliers, autocomplete, Trends and the EDGAR triggers. Output: a ranked board of 30 candidates, each with 3 packages.
- **Wire packaging-first into `script_engine`:** promise → hook tournament → retention map → draft → gold-set bar.
- **Publishing kit generator:** chapters, description with sources, pinned comment, end-screen hand-off, playlist, disclosure decision, SRT.
- **Shorts derivative v1:** the machine-state Short plus the document-reveal Short, 3 per flagship.
- **Publish 2 more flagships** from the demand board. Suggested: one *Declaration* (a famous recent bankruptcy) and one *Fine Print* (a mass-familiar contract: gift cards or credit-card rewards terms).

### Days 46–90: calibrate and scale carefully
- **After 4–6 uploads:** re-weight the judges and lint from real retention, retire rules that don't predict drops, and promote the ones that do.
- **First companion pages** (bold idea 1) for the existing episodes. Measure referral traffic and sign-ups.
- **The first "72 Hours" timely episode,** to test outlier odds on fresh filings.
- **Pilot one language** (Spanish or German audio track plus localized metadata) on the best-performing episode.
- **Cadence:** 2–3 flagships a month, plus 8–12 Shorts, plus weekly community posts (a poll for the next topic).
- **Sponsorship readiness:** a media kit once average views per video exceed ~20–30K. The finance and fintech categories pay best.
- **Engineering freeze** on LoRA, new sourcing adapters and the music generator. Delete the committee engine.

**90-day success test.** All of these:
- 6–8 flagships live;
- Intro (30 s) retention ≥ 60%;
- average % viewed ≥ 35% on 12+ min videos;
- at least one video at 3× channel median;
- a calibrated judge that predicts the real 30 s retention within ±10 points;
- zero policy strikes.

---

## Sources

**YouTube policy and product**
- [YouTube Help: channel monetization policies (inauthentic and reused content)](https://support.google.com/youtube/answer/1311392)
- [TechCrunch, 2026-07-20: YouTube clarifies policies around AI slop](https://techcrunch.com/2026/07/20/youtube-clarifies-policies-around-ai-slop-and-upsetting-videos/)
- [Tubefilter, 2026-07-13: inauthentic content monetization update](https://www.tubefilter.com/2026/07/13/youtube-inauthentic-content-monetization-policy-update/)
- [WinBuzzer: three monetization lines](https://winbuzzer.com/2026/07/23/youtube-draws-three-monetization-lines-around-ai-slop-xcxwbn/)
- [Metricool: what counts as slop](https://metricool.com/youtube-ai-content-rules-monetization/)
- [Search Engine Journal: mass-produced content update](https://www.searchenginejournal.com/youtube-targets-mass-produced-content-in-monetization-update/550337/)
- [TechRepublic](https://techrepublic.com/article/news-youtube-ai-video-monetization-rules)
- [The Next Web: faceless creators as collateral damage](https://thenextweb.com/news/youtube-ai-slop-crackdown-faceless-creators-collateral-damage)
- [Let's Data Science: crackdown on faceless monetization](https://letsdatascience.com/news/youtube-cracks-down-on-faceless-creators-monetization-e3bb5892)
- [WebProNews](https://www.webpronews.com/youtubes-war-on-ai-slop-collides-with-faceless-creators-who-built-the-platform-first/)
- [revid policy guide (Nov 2026 reports)](https://www.revid.ai/youtube-ai-monetization-policy)
- [YouTube Help 14328491: disclosing altered or synthetic content](https://support.google.com/youtube/answer/14328491)
- [YouTube blog: improving AI labels](https://blog.youtube/news-and-events/improving-ai-labels-viewers-creators/)
- [KTVU: automatic AI labels](https://www.ktvu.com/news/youtube-ai-content-labels-auto-detection-2026)
- [YouTube Help 16391400: A/B test titles and thumbnails](https://support.google.com/youtube/answer/16391400)
- [SEJ: title A/B testing rolls out globally](https://www.searchenginejournal.com/youtube-title-a-b-testing-rolls-out-globally-to-creators)
- [YouTube Help 1715160: key moments for audience retention](https://support.google.com/youtube/answer/1715160)
- [YouTube Help 16533387: recommendation system](https://support.google.com/youtube/answer/16533387)
- [YouTube Help 6175006: mid-roll ads](https://support.google.com/youtube/answer/6175006)
- [YouTube Analytics API metrics](https://developers.google.com/youtube/analytics/metrics)
- [YouTube blog: auto dubbing explained](https://blog.youtube/creator-and-artist-stories/youtube-auto-dubbing-explained/)
- [Metricool: multi-language audio](https://metricool.com/youtube-multi-language-audio/)

**Growth and benchmarks**
- [AIR: Shorts and long-form, 18,000 channels](https://air.io/en/audience-growth/do-youtube-shorts-help-your-long-form-videos-grow-data-from-18000-channels)
- [DataSlayer: 2025 algorithm](https://www.dataslayer.ai/blog/youtube-algorithm-2025-how-to-get-your-videos-recommended)
- [Tubefilter: Metricool Shorts and long-form study](https://www.tubefilter.com/2026/08/03/youtube-shorts-long-form-study-metricool/)
- [Tubefilter: Little Dot video-length whitepaper](https://tubefilter.com/2026/02/12/little-dot-youtube-video-length-whitepaper-viewer-habits-2026)
- [Tubefilter: Nielsen Gauge, YouTube record TV share](https://www.tubefilter.com/2026/10/22/nielsen-the-gauge-youtube-record-watch-time-share-us-tv/)
- [AIR: 2026 algorithm changes](https://air.io/en/trending/youtube-algorithm-in-2026-month-by-month-changes-that-affect-your-views)
- [IBTimes: satisfaction and returning viewers](https://www.ibtimes.sg/A000Nka)
- [YouMind: CTR and AVD benchmarks](https://youmind.com/blog/good-youtube-ctr-and-average-view-duration-benchmarks-guide)
- [humbleandbrag: CTR benchmarks](https://humbleandbrag.com/blog/youtube-ctr-benchmarks)
- [vidIQ: audience retention](https://vidiq.com/blog/post/increase-audience-retention-youtube/)
- [Stripo: YouTube benchmarks](https://research.stripo.email/youtube-benchmarks)
- [overseeros: first-30-seconds audit](https://www.overseeros.com/blog/youtube-first-30-seconds-audit)
- [vidIQ: playlists](https://vidiq.com/blog/post/youtube-playlists/)
- [gyre: end screens](https://gyre.pro/blog/how-to-create-high-converting-youtube-end-screens-tips-and-examples)
- [Creator Science: Paddy Galloway](https://podcast.creatorscience.com/paddy-galloway/)
- [Colin and Samir: new rules of YouTube](https://www.colinandsamir.com/resources/the-new-rules-of-youtube-from-paddy-galloway)
- [Social Media Examiner: research tab and ideas](https://www.socialmediaexaminer.com/youtube-research-tab-how-to-find-youtube-content-ideas/)

**Economics and competitors**
- [vidIQ: most profitable niches](https://www.vidiq.com/blog/post/most-profitable-youtube-niches)
- [OutlierKit: RPM benchmarks](https://outlierkit.com/resources/youtube-rpm-benchmarks/)
- [1of10: CPM and RPM by niche](https://www.1of10.com/blog/youtube-cpm-rpm-by-niche/)
- [OutlierKit: sponsorship rates](https://outlierkit.com/resources/youtube-sponsorship-rates/)
- [Creators Agency: finance sponsorship rates](https://creatorsagency.co/blog/youtube-sponsorship-rates-finance-creators-2026)
- [SponsorRadar: Modern MBA](https://sponsorradar.com/channels/modernmba)
- [CreatorDB: Modern MBA](https://creatordb.app/creatorstats/modernmba/)

**In-repo evidence**
- `docs/research/REFERENCE_CHANNELS.md`
- `docs/research/HOUSE_CRAFT.md`
- `docs/SCRIPT_PIPELINE.md`
- `out/ep01/critic_v8.md`
- `out/ep01/v8_platform_issues.md`
- `examples/ep02_aairpass/script_lab/ab.md`
- `examples/pipeline_runs/how_cash_payers_fund_card_rewards/`
- `fixtures/channel_business.json`
