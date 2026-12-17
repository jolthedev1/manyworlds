# Reference channels: what the best business, finance and history channels actually do

*Research date: 2026-12-17. Companion to [HOUSE_CRAFT.md](HOUSE_CRAFT.md), which turns this into rules, and to `studio/craft/house_craft.yaml`, which agents load.*

## How to read this

**Evidence labels.** Every claim carries one:

- **[data]**: read from the channel's public `/videos` page, a playlist page or a YouTube search page on 2026-12-17. About 40 page reads in total, spaced out. YouTube rounds view counts ("662K"). Ages are YouTube's own ("1y ago" can mean 12–23 months), so the upload cadence is approximate.
- **[thumb]**: we looked at the thumbnail itself. Twenty outlier thumbnails were studied in a scratch folder and are not stored in the repo.
- **[cited]**: a source is linked.
- **[obs]**: a description of the channel's craft from prior viewing. It was **not re-watched this session**, because we do not download video, audio or transcripts. Treat it as a hypothesis, and confirm it by watching before building a rule on it alone.

**Method limits.**
- In this environment the web-fetch tool can reach almost no third-party sites (Social Blade, Wikipedia, Reddit and Substack are blocked), and web search returns summaries. Creator-process claims therefore lean on what those summaries quote, and are flagged when the source is weak.
- "Median" means the median of the last 30 uploads longer than 2 minutes. Shorts are excluded.
- "Outlier ratio" means a video's views divided by that median. Paddy Galloway, Creator Hooks and OutlierKit all use this baseline method ([THUMBNAIL_CRAFT §3.4](THUMBNAIL_CRAFT.md)).
- For channels with slow cadence, 30 uploads is the whole recent catalogue (OverSimplified, LEMMiNO, Historia Civilis, Business Casual, Fall of Civilizations).

---

## 0. The numbers side by side [data]

| Channel | Subs | Median views (last 30) | Median length | Uploads / month | Max ÷ median | Share > 2× median |
|---|---|---|---|---|---|---|
| WSJ *The Economics Of* (playlist, 61 eps < 25 min) | 6.75M (WSJ) | ~1.0M | 6.7 min | ~1 | 4.9 | — |
| Modern MBA | 863K | 313K | 38.7 min | ~2.5 | 5.8 | 30% |
| Casual Economics | 96K | 229K (12 videos) | 13.3 min | ~0.5 | **16.2** | 33% |
| Wendover Productions | 4.92M | 1.0M | 19.2 min | ~2.5 | 2.3 | 3% |
| Johnny Harris | 8.04M | 3.8M | 41.5 min | ~2.4 | 2.2 | 7% |
| PolyMatter | 1.93M | 286K | 18.7 min | ~1.2 | 3.4 | 20% |
| How Money Works | 1.77M | 905K | 19.4 min | ~4.3 | 3.4 | 13% |
| Economics Explained | 2.9M | 620K | 17.3 min | ~5 | 4.0 | 10% |
| Patrick Boyle | 1.38M | **1.5M** | 35.7 min | ~5 | **1.7** | **0%** |
| Company Man | 1.81M | 202K | 11.4 min | ~5 | 4.2 | 7% |
| Magnates Media | 1.86M | 823K | 33.4 min | ~0.8 | 9.5 | 17% |
| ColdFusion | 5.27M | ~1.2M (search sample) | ~19 min | ~4 | ~2.5 | — |
| Business Casual (mostly dormant) | 1.15M | 413K | 8.4 min | ~0.4 | 12.8 | 30% |
| LEMMiNO | 5.93M | 6.4M | 18.7 min | ~0.3 | 6.7 | 20% |
| OverSimplified | 9.71M | 39.5M | 19.9 min | ~0.3 | 2.7 | 3% |
| Historia Civilis | 1.09M | 1.95M | 25.9 min | ~0.3 | 3.7 | 10% |
| Fall of Civilizations | 1.53M | 4.15M | **3 h 5 min** | ~0.4 | 9.9 | 17% |
| Kings and Generals | 4.23M | 293K | 20.2 min | **~15** | 2.7 | 3% |
| Mustard (aviation history) | 2.4M | **6.95M** | 13.5 min | ~0.4 | 2.9 | 10% |
| *Outliers and small channels found* | | | | | | |
| MegaloMedia | 246K | 46K | 30.8 min | ~1.2 | **55.9** | 40% |
| The Money Story | 17K | 3K | 15.6 min | ~7 | **3,226** | 29% |
| FINAiUS | 811K | 726K | 49.1 min | ~1.2 | 5.2 | 7% |
| James Jani | 2.22M | 1.7M | 21.1 min | ~0.3 | 11.2 | 41% |
| Asianometry | 977K | 272K | 22.4 min | ~10 | 3.5 | 10% |
| Wall Street Millennial | 373K | 188K | 15.9 min | ~10 | 2.5 | 3% |
| Logically Answered | 930K | 138K | 15.3 min | ~10 | 5.3 | 13% |
| Moconomy (cautionary) | 1.29M | **5K** | 47.8 min | **~26** | 15.6 | 27% |

### What the table says before any craft analysis

1. **Slow beats fast for per-video views.**
   - The four slowest channels (about one video every three months: LEMMiNO, OverSimplified, Historia Civilis, Mustard) have the highest views per video relative to subscribers.
   - The fastest (Kings and Generals at ~15 a month, Moconomy at ~26 a month) have the lowest. Kings and Generals' median is 7% of its subscriber count. Moconomy's is 0.4%.
   - Cadence does not cause views by itself. But nobody at the top ships a templated video every day.
2. **Persona flattens variance.**
   - Patrick Boyle's last 30 videos all landed between 0.64× and 1.7× the median, and the median exceeds his subscriber count. People come for him, not the topic.
   - Topic-driven channels (MegaloMedia, Casual Economics, Business Casual, James Jani, Modern MBA) have fat tails. 30–40% of their uploads clear 2× the median. Their outliers are made by the topic and the packaging.
3. **Nobody at the top makes four-minute videos.**
   - WSJ's shortest franchise runs 4–10 min (median 6.7). Faceless explainers cluster at 13–20 min. Deep dives run 30–50 min.
   - Mid-roll ads need 8 min or more ([YouTube Help 6175006](https://support.google.com/youtube/answer/6175006)).
   - Ep01 runs 3:53. It is too short to earn mid-rolls, and shorter than every reference channel's median.
4. **Small channels can break out with one video.**
   - Casual Economics (96K subscribers): 3.7M views on one video.
   - MegaloMedia (246K): 2.6M.
   - The Money Story (17K): 10M in six days.
   - Each time it was a single topic and package combination. Section 3 shows what those combinations share.

---

## 1. Per-channel notes

### WSJ — *The Economics Of*
- **Format [data].** 61 episodes under 25 min. Median 6.7 min and about 1.0M views. One-hour compilations ("The Business Strategies Behind Chick-fil-A, Costco, Starbucks and More") reach **12.7M**, the series' biggest number by far.
- **Outliers [data].**

  | Views | Video |
  |---|---|
  | 4.9M | Why Aldi Is America's Fastest Growing Grocery Store |
  | 4.7M | Behind Chick-fil-A's Unconventional Franchise Model |
  | 4.1M | 7-Eleven Is Reinventing Its $17B Food Business to Be More Japanese |
  | 3.3M | Why Major Meal Kit Companies Lose 90% of Customers in a Year |
  | 3.2M | Why These Three Letters Are on Billions of Zippers |
  | 2.8M | Why Marriott, Hilton and Hyatt Don't Actually Own Most of Their Hotels |
  | 2.6M | Why Starbucks Operates Like a Bank |

- **Duds [data].** All between 86K and 199K:
  - How 23 Million Flowers Are Delivered
  - Behind the $800 Million Girl Scout Cookie Empire
  - How 'Baby Yoda' Unlocked Build-A-Bear's New Business Strategy
  - Warby Parker
  - How Ben & Jerry's Activism Helps Scoop Up Customers
  - Carhartt
- **Why it works.**
  - Every winner is a **mass-familiar brand plus one counter-intuitive operating fact**: the hotel chain that doesn't own hotels, the coffee chain that is a bank, the zipper nobody notices.
  - The losers are niche brands, or marketing-flavoured "how they built a following" angles with no paradox.
  - *Why Starbucks Operates Like a Bank* is our ep01 premise, applied to a coffee shop, and it pulled 2.6M.
- **Packaging [thumb].**
  - One real photograph of the iconic object, no headline text, and a small "WSJ | The Economics of" wordmark in the corner.
  - Examples: the Aldi storefront with a queue; the Starbucks siren on a wall; a YKK zipper pull in macro with a thin callout ring and a leader line to the letters.
  - The object is the hook. The title carries the paradox.
- **Structure and visuals [obs].**
  - A reporter's voice-over, interviews with executives and analysts, WSJ-styled animated charts, and on-screen chapter titles.
  - Opens on a strong statistic over the iconic visual. Closes on the open strategic risk ("may not be enough").
- **Steal.**
  - The paradox formula for topic selection.
  - The single-object thumbnail.
  - Compilations once a theme has 6–10 episodes.
- **Don't steal.** The interview-led format. We cannot get access interviews, so our "interview" is the filing.

### Modern MBA
- **Format [data].** Median 38.7 min (up to 67). About 2.5 uploads a month. Median 313K views on 863K subscribers.
- **Outliers [data].**

  | Ratio | Views | Video |
  |---|---|---|
  | 5.8× | 1.8M | The Crumbling Business of Marijuana |
  | 2.7× | 858K | Why Buffets Suddenly Disappeared |
  | 2.3× | — | Why Self-Checkout Failed to Replace Cashiers |
  | 2.3× | — | Why Texas BBQ Joints Rarely Survive |
  | 2.2× | — | How Pizzerias Really Make Money |
  | 2.1× | — | Bars Have 90% Margins. Most Still Go Broke. (3 weeks old) |

- **Underperformers [data].** Mostly tech or abstract:
  - Why GoPro Lost Its Edge, 0.39×
  - Can Ukraine Break China's Grip on Critical Minerals?, 0.41×
  - Why the AI Boom Looks Like the Dot-Com Bubble, 0.51×
  - How People Make Money Eating on Camera, 0.30×
- **Why it works.**
  - **Unit economics of businesses everyone has stood inside.** The viewer has been to a buffet, a bar, a pizzeria. The video explains a thing they have seen but never understood.
  - Titles state a paradox about something ordinary: 90% margins, yet broke.
- **Packaging [thumb].**
  - A franchise lock-up: "THE ECONOMICS OF" over one word set in the subject's own signage style (a neon "Bars", a buffet-sign "BUFFETS", a leafy "WEED").
  - Over a dense, warm real-world photo of the place.
  - The thumbnail text never repeats the title.
- **Narration and visuals [obs].**
  - Calm, expert, first-person-plural explanation ("let's look at the numbers").
  - Long chapters, each built around one cost line. Charts of P&L items. Lots of real B-roll of the industry.
  - The channel says its analysis rests on about a decade of corporate management experience. That claim comes from the channel description as quoted by third-party trackers in search results; the [Patreon](https://www.patreon.com/c/modernmba) is the closest first-party page.
- **Steal.**
  - "Everyday business, hidden economics".
  - The franchise lock-up.
  - One cost or revenue line per chapter.
- **Don't steal.** The 40-minute length at our stage. It needs a library of B-roll we don't have.

### Casual Economics (`@casual_economics`)
- **Format [data].** 96.4K subscribers, 12 videos, median 13.3 min, roughly one upload every two months.
- **Outliers [data].**

  | Ratio | Views | Video |
  |---|---|---|
  | 16.2× | 3.7M | The Great Depression in 12 Minutes (Casual Economics) |
  | 3.6× | 825K | How Switzerland Became INSANELY Rich Without Any Resources |
  | 2.0× | 452K | The 2008 Financial Crisis in 12 Minutes |

- **Why it works.**
  - **A canonical, huge topic plus a time-boxed promise**: "in 12 minutes".
  - The compression is the value proposition. It is an evergreen search-and-suggest magnet.
- **Visual grammar [thumb].**
  - Simple cartoon characters (round heads, suits, worried mouths) standing on a US map, with a red crash arrow.
  - Big plain topic text.
- **Steal.**
  - Canonical topics, compressed, with characters.
  - The "in N minutes" frame for one in every five or six episodes.
- **Note.** It is the owner's reference and a genuine small-channel outlier. The replicable part is topic plus promise, not the art.

### Wendover Productions
- **Format [data].** Median 19.2 min, about 2.5 a month. Remarkably flat: max ÷ median 2.3, and 3% of uploads over 2×.
- **Our topic, already made [data].** *How Airlines Quietly Became Banks*: 7.37M views, 5 years ago.
- **Recent videos [data].**
  - How the Channel Tunnel Works (2.3M)
  - How Red Bull Built Its Empire (1.7M)
  - Why Fast Food Got So Expensive (1.5M)
  - Why There Are So Many Different Hotel Brands (1.3M)
- **Why it works [obs].**
  - Systems explained as logistics puzzles.
  - Dense, fast narration with dry asides.
  - A fixed house library of flat-vector maps, icons and charts, so every video looks like Wendover.
  - Topics are "how does this thing you use actually work".
  - Topic selection is not systematic, by Denby's own account ([Oxford Union interview summary](https://summify.io/discover/wendover-productions-sam-denby-interview-at-the-oxford-union-_q8k3q); a weak source).
- **Packaging [thumb].**
  - The airline video's thumbnail text, "Why Airlines Don't Make Money Flying", is a different sentence from its title, "How Airlines Quietly Became Banks". Title and thumbnail split the job.
- **Steal.**
  - A fixed icon and map library.
  - Title and thumbnail as two halves of one idea.
- **Implication for ep01.** See §3.

### Johnny Harris
- **Format [data].** 8.04M subscribers, median 3.8M views, median 41.5 min (up to 3 hours).
- **Titles [data].**
  - "The REAL reason the US can't beat Iran"
  - "The REAL reason China built so much"
  - "Why the US is deporting so many people"
- **Visual grammar [obs; partly cited].**
  - **Visible investigation**: printed maps on a desk, marker annotations, archival documents with highlighted lines, paper and film textures.
  - Big animated maps built in After Effects with GEOlayers ([aescripts on maps for Johnny Harris](https://aescripts.com/learn/making-maps-for-johnny-harris---volcanoes); [his "How I Make My Maps", summarised](https://rosetta.to/u/johnnyharris/how-i-make-my-maps)).
  - Music that swells, then cuts to silence on a reveal.
  - A first-person host ("I wanted to know why...").
- **Steal.**
  - Investigation-as-visual: the desk, the highlighter and the map are recurring locations.
  - Silence as punctuation.
- **Don't steal.** The on-camera host and 40-minute sprawl.

### PolyMatter
- **Format [data].** Median 18.7 min, about 1.2 a month.
- **Outliers [data].**
  - Russia is Running Out of People (3.4×)
  - The College Enrollment Crisis (3.4×)
  - Why There Are No Flights Between India and China (3.2×)
- **Why it works [obs].**
  - A single crisp thesis, argued like an essay.
  - A restrained, consistent flat-illustration house style with texture. Charts drawn in the same style as the illustrations.
- **Packaging [thumb].** Visual puns on the subject's own branding. For example, a vodka bottle labelled "ABSOLUT Demographic DISASTER" with the tag "RUSSIA'S DEMOGRAPHIC CRISIS".
- **Steal.** The brand-parody thumbnail pun, used sparingly. One thesis per video.

### How Money Works
- **Format [data].** Median 19.4 min, about 4.3 a month, median 905K.
- **Titles [data].** Hedged, sardonic and conversational:
  - "Why A National Debt Default Now Looks Genuinely Possible... (sort of)" (3.4×)
  - "WTF Is Happening To The Car Market?"
  - "It Turns Out Layoffs Have Consequences"
- **Why it works [obs].**
  - Fast, sarcastic narration with a joke every few lines.
  - **Ironic stock-footage cutaways**: the narration says "investors were thrilled" over stock footage of someone falling off a bike.
  - Macro and topical: it rides the news cycle.
- **Steal.** The ironic cutaway. It is the cheapest humour engine there is: stock footage plus juxtaposition.
- **Don't steal.** The news-cycle dependence, and the joke density at the expense of accuracy.

### Economics Explained
- **Format [data].** Median 17.3 min, about 5 a month, median 620K.
- **Titles [data].** Provocative claims about countries:
  - "AI Is Speedrunning India's Economic Demise" (4.0×)
  - "Australia May Have Just Solved The Housing Crisis"
  - "Economics Is A Junk Science"
- **Packaging [thumb].** A real news-style photo with one yellow label bar ("AI IN THE THIRD WORLD") and a corner channel badge.
- **Steal.** Very little beyond the bold claim in the title. The visuals are generic stock [obs].

### Patrick Boyle
- **Format [data].** Median 35.7 min, about 5 a month. Median 1.5M views on 1.38M subscribers. The lowest variance of any channel studied: max ÷ median 1.7.
- **Titles [data].** Wry and pun-driven:
  - "Scott Bessent Is at War With Prices — and Prices Are Winning!"
  - "Nvidia Had No Plan B"
  - "SpaceX: The Biggest Money Loser in IPO History"
- **Who [cited].** A former hedge fund manager and investment banker, now a university professor ([Patreon about](https://www.patreon.com/PatrickBoyleOnFinance/about)). "Dry, meme-aware humour in titles" is a third-party description ([CreatorDB](https://creatordb.app/creatorstats/pboyle/)).
- **Why it works [obs].**
  - **Deadpan irony delivered with total credibility.**
  - Long monologue on camera, cut with charts and stock footage.
  - He states an opinion, then backs it with history.
  - Jokes are understatement and absurd juxtaposition, never mugging.
- **Steal.** The tone: deadpan, sceptical, historically literate.
- **Don't steal.** The on-camera expert persona. An AI "finance expert" persona is exactly what YouTube's July 2026 clarification de-monetises (see HOUSE_CRAFT §5).

### Company Man
- **Format [data].** Median 11.4 min, about 5 a month, median 202K.
- **Titles [data].** Strict franchise titles:
  - "X – Why They're Successful"
  - "The Decline of X... What Happened?" (82-video playlist)
  - "X vs. Y"
- **Outliers [data].** The rivalry titles:
  - The Root Beer Wars (4.2×)
  - Gatorade vs. Powerade (3.1×)
  - Sega vs. Nintendo (2.0×)
- **Weakest [data].** Bayer – Why They're Hated (0.31×).
- **Packaging [thumb].** Four brand logos in a grid with "VS".
- **Steal.**
  - Rivalry is the cheapest conflict engine in business storytelling.
  - Franchise titles lower packaging cost.

### Magnates Media
- **Format [data].** Median 33.4 min, about 0.8 a month, median 823K.
- **Outliers [data].**
  - Rockefeller: The World's First Billionaire (7.8M, 9.5×)
  - The CRAZY Truth About McDonald's (3.5×)
  - The INSANE Truth About IKEA (2.8×)
  - The Nazi Brothers Who Started Rival Shoe Companies (1.6M)
- **Weakest [data].** Thomas Edison: The IDIOT Who Changed The World (0.32×).
- **Why it works [obs; partly cited].**
  - Rise-and-fall biographies of founders and dynasties.
  - Dramatic narration, cinematic archival and stock montage, heavy sound design.
  - Faceless by design ([CreatorDB profile](https://creatordb.app/creatorstats/magnatesmedia/)).
- **Packaging [thumb].** The Rockefeller thumbnail is a saturated red "DARK TRUTH" banner over a portrait and piles of green cash. It works, but the style is loud and dated.
- **Steal.** Person-centred stories. A founder with a want beats an abstract mechanism.

### ColdFusion
- **Format [data from a search page].** 5.27M subscribers. Recent videos run 17–29 min, at 0.3–2.9M views.
- **Titles [data].**
  - "The NVIDIA Scandal Goes Deeper than You Think"
  - "Volkswagen is in Serious Crisis"
  - "Whoops. Another Forbes 30u30 Facing Prison"
  - "Dropbox Was Worth $10 Billion. Then Everyone Left"
- **Who [cited].** Dagogo Altraide creates and narrates every video, and the background music is his own, produced as "Burn Water" ([channel description, via search](https://www.youtube.com/@ColdFusion); [Burn Water note](https://rosetta.to/u/coldfusion/topic/music-production); [Tubefilter 2017](https://www.tubefilter.com/2017/10/19/youtube-millionaires-cold-fusion-tv/)).
- **Why it works [obs].**
  - A calm, warm, unhurried narrator with a fixed opening ritual.
  - A chill electronic score that *is* the brand.
  - News-adjacent business stories told as narratives with a "how did it come to this" arc.
- **Steal.** A signature sonic identity: one composer voice across all episodes.

### Business Casual
- **Format [data].** The last 30 uploads span about 7 years, so the channel is effectively dormant. Median 8.4 min.
- **Outliers [data].** Gilded-Age biographies:
  - J.P. Morgan Documentary: How One Man Financed America (5.3M, 12.8×)
  - How Andrew Carnegie Became The Richest Man In The World (4.0M)
- **Style [obs].** Cut-out collage animation of archival photographs.
- **Steal.** Biographies of financiers draw on public-domain archives, which is our sourcing strength.

### LEMMiNO
- **Format [data].** About 30 videos in 9 years. Median 6.4M.
- **Outliers [data].**
  - Cicada 3301: An Internet Mystery (43M)
  - The Vanishing of Flight 370 (30M)
  - The Search For D. B. Cooper (24M)
- **Process [cited, third-party Q&A summaries].**
  - First drafts run 3–4× the length of the final script.
  - He edits in Premiere, After Effects and Cinema 4D.
  - A video is "done" when the pacing feels right and every major story beat is covered.
  - Sources: [Q&A](https://rosetta.to/u/lemmino/3-000-000-q-a), [Q&A](https://rosetta.to/u/lemmino/5-000-000-q-a).
- **Why it works [obs].**
  - Mystery structure: a cold open in atmosphere, chaptered acts, evidence presented in the order an investigator would meet it.
  - Measured narration with long pauses.
  - Minimal elegant typography and 3D-reconstructed environments.
  - His own score.
  - Plain, unexclaimed titles.
- **Steal.**
  - Mystery structure for document stories.
  - Over-research, then cut to a third.
  - The restraint.

### OverSimplified
- **Format [data].** Median 39.5M views, about 20 min per part, multi-part series, very slow cadence.
- **Why it works [obs].**
  - Every historical actor becomes a *character* with a want and a voice.
  - A joke every 10–20 seconds, from anachronism, deadpan narration against absurd visuals, and running gags across parts.
  - Simple stick-figure art that reads instantly.
  - Cliffhanger part endings.
- **Steal.**
  - Give institutions and executives wants and a voice. Quoting their own filings serves as "dialogue".
  - The running gag.
  - Part structure for big stories.

### Historia Civilis
- **Format [data].** 1.09M subscribers, median 1.95M, about 26 min, roughly one upload every three months.
- **Outlier [data].** The Longest Year in Human History (46 B.C.E.) (7.3M).
- **Visual grammar [obs].**
  - **Every person is a coloured square with a name**, moving on a minimalist map. Squares gather into factions, chase, vanish.
  - Ancient sources are quoted on screen as text with a citation.
  - The same symbol system has run across every episode for years.
  - Fans describe the animation as adding humour while staying impartial ([Tildes thread](https://tildes.net/~humanities.history/lm9/the_trial_of_charles_i_1649)).
- **Steal.** An abstract token system. One shape per actor, persistent through the episode and the channel. It is cheap to animate with code, has zero likeness risk, and lets viewers track complex deals.

### Fall of Civilizations
- **Format [data].** Median 3 hours 5 min, about 0.4 a month.
- **Outliers [data].**
  - The Sumerians (41M)
  - The Assyrians (22M)
- **Production [cited].**
  - Paul Cooper writes, produces and hosts.
  - Primary texts are read by voice actors in the original languages, with original and commissioned music.
  - Drone footage of ruins, maps and satellite imagery.
  - Sources: [Apple Podcasts listing](https://podcasts.apple.com/us/podcast/id1449884495), [IMDb summary](https://www.imdb.com/title/tt12384722/plotsummary).
- **Why it works [obs].**
  - Slow, elegiac narration.
  - Each episode opens on a primary-source reading or a poem.
  - Melancholy is the product.
- **Steal.** The primary source as the emotional centre: read the key document line aloud, slowly, as a reading.

### Kings and Generals
- **Format [data].** 4.23M subscribers, about 15 uploads a month, median 293K (7% of subscribers).
- **Outliers [data].** Superlatives:
  - Largest Land Battle Before WWI Caused the First Russian Revolution (2.7×)
  - The Biggest Rebellion Against the British Empire in History (1.8×)
- **Production [cited].**
  - A team of researchers, narrators, animators and editors.
  - Contracted studios break scripts into scenes with detailed visual descriptions.
  - Sources: [Asterman case](https://asterman.org/works/creating-videos-for-the-kings-and-generals-youtube-channel), [case study](https://becomeviral.com/blog/kings-and-generals-case-study).
- **Visual grammar [obs].** Total-War-style animated maps with unit blocks and arrows.
- **Lesson.** A factory format scales output, not per-video views. The map-as-stage grammar is worth taking. The cadence is not.

### Mustard (aviation and engineering history)
- **Format [data].** 2.4M subscribers, median **6.95M views**, about 13.5 min, roughly one video every 2–3 months.
- **Outliers [data].**
  - What Happened To The Nautilus? (20M)
  - This Jet Terrified the West: The MiG-25 Foxbat (14M)
- **Why it works [obs].**
  - Photoreal 3D recreations of machines that no longer exist, with physically plausible motion.
  - A curious, warm narrator.
  - "What happened to X?" mysteries about objects.
- **Relevance.** This is the closest proof that a faceless, reconstructed-visual history channel at about 13 min can average 7M views. It wins on craft per video, not volume.

### Small and outlier channels found (business and finance)
- **MegaloMedia (246K subscribers, median 46K) [data; thumb].**
  - BlackRock Is Terrifying. (2.6M, **55.9×**)
  - The Bedroom Trader Who Humiliated Every Banker in Japan (874K, 18.8×)
  - The Biggest Fraud in UK's Financial History (14×)
  - Marc Rich: The Most Powerful Man You've Never Heard Of (4.8×)
  - Thumbnails are understated: a short lowercase sentence with a full stop ("They own everything.") and a small "BlackRock" label on an anonymous neoclassical building; "it's him." with an arrow to a red-lit figure at trading screens.
  - **Lesson:** an emotional verdict in the title ("Terrifying."), and a whisper, not a shout, in the thumbnail.
- **The Money Story (17K subscribers, median 3K) [data; thumb].**
  - The Trillion-Dollar Secret Inside Ambani's Vantara (**10M in 6 days**)
  - The One Vote That Ended Tata's Most Powerful Chairman (178×)
  - Thumbnails are tabloid (taped mouths, torn photos, struck-through labels).
  - **Lesson:** famous names plus a specific moment ("one vote") plus a secret, on a timely subject, can explode from zero subscribers. The packaging, not the channel, carried it.
- **FINAiUS (811K, median 726K, ~49 min) [data].**
  - The Secret History of The Vatican's Wealth (3.8M)
  - Bank of America – The Cartel of U.S. Finance (1.2M)
  - Long institutional finance documentaries work at scale.
- **James Jani [data].** The Fake Genius: a $30 BILLION Fraud. (11M). Essay-documentaries about fraud and ideology, very slow cadence.
- **Asianometry [data].** About 10 a month, slides and narration, deep industrial history, median 272K.
  - *Why Airlines Don't Make Airplanes* got 0.41×. Airline-industry topics have been soft for him.
- **Moconomy [data].** 1.29M subscribers. Recent uploads have a **median of 5K views** at about 26 uploads a month. That is what high-cadence compilation-style uploads look like after the audience (or the system) stops responding. Treat it as a cautionary data point; the cause is not known.

---

## 2. Patterns across channels

### 2.1 Title formulas that produced outliers in this sample [data]

| Formula | Examples (ratio to channel median) |
|---|---|
| **Why [mass-familiar brand] [does something counter-intuitive]** | Starbucks Operates Like a Bank (2.6×); Marriott... Don't Actually Own Most of Their Hotels (2.8×); Haribo Refuses to Expand (2.7×); Why Buffets Suddenly Disappeared (2.7×) |
| **[Striking stat]. [Paradox].** | Bars Have 90% Margins. Most Still Go Broke. (2.1× in 3 weeks); Dropbox Was Worth $10 Billion. Then Everyone Left |
| **[Powerful entity] Is [one-word verdict].** | BlackRock Is Terrifying. (55.9×) |
| **The [small actor] Who [beat/humiliated] [big group]** | The Bedroom Trader Who Humiliated Every Banker in Japan (18.8×) |
| **The [one small thing] That [ended/built] [big thing]** | The One Vote That Ended Tata's Most Powerful Chairman (178×); Why These Three Letters Are on Billions of Zippers (3.2×) |
| **[Canonical event] in [N] Minutes** | The Great Depression in 12 Minutes (16.2×) |
| **[A] vs. [B] / The [X] Wars** | The Root Beer Wars (4.2×); Gatorade vs. Powerade (3.1×) |
| **[Person]: The [superlative]** | Rockefeller: The World's First Billionaire (9.5×); J.P. Morgan... How One Man Financed America (12.8×) |
| **What Happened To [X]?** | What Happened To The Nautilus? (20M); The Decline of X... What Happened? (franchise) |
| **[Superlative] [event]** | Largest Land Battle Before WWI... (2.7×); The Biggest Fraud in UK's Financial History (14×) |

**Losing or saturated patterns [data]:**
- "The Untold Story of X". A YouTube search returns dozens of 2026 uploads with this frame at 2–100 views each.
- "The CRAZY/INSANE/DARK Truth About X" (Magnates' 2–3-year-old style; its newest videos have dropped the caps).
- Marketing-flavoured "how X built a cult following" (WSJ's bottom six).

### 2.2 Thumbnails that work in this genre [thumb]
- **One real, iconic object, no text** (WSJ). This works when the brand is mass-familiar.
- **Franchise lock-up plus the subject's own lettering** (Modern MBA).
- **Understated sentence-case verdict with a period** (MegaloMedia). It reads as intimate and ominous at phone size.
- **Brand-parody pun** (PolyMatter).
- **Logos and "VS"** (Company Man).

In every case the thumbnail text is not the title. More detail is in [THUMBNAIL_CRAFT.md](THUMBNAIL_CRAFT.md) and [THUMBNAIL_INTELLIGENCE.md](THUMBNAIL_INTELLIGENCE.md).

### 2.3 Structure and voice: what the top channels share [obs, with the cited canon in HOUSE_CRAFT]
1. **A person, or something acting like one, wants something.**
   - Rockefeller, the bedroom trader, the Tata chairman, OverSimplified's Napoleon.
   - Even Historia Civilis's squares have names and wants.
   - The mechanism is explained *through* someone's decision.
2. **A token system that persists.**
   - Squares (Historia Civilis), unit blocks on a map (Kings and Generals), a fixed icon library (Wendover), a desk with papers (Johnny Harris).
   - Viewers learn the grammar once and then follow complex moves without narration.
3. **One signature sonic identity.** Own music (ColdFusion, LEMMiNO), commissioned or recreated music (Fall of Civilizations), and silence on reveals (Johnny Harris).
4. **Restraint in the voice.**
   - The biggest channels are calm (LEMMiNO, ColdFusion, Fall of Civilizations, Patrick Boyle), and the humour is deadpan.
   - Hype voices (all-caps titles) are on the way down in this sample.
5. **Long enough to be worth the click.** 13–20 min for faceless explainers. Under 10 min only with a powerful brand (WSJ) or a compression promise (Casual Economics).

---

## 3. Finding that changes ep01: the topic is taken and being farmed [data]

A YouTube search on 2026-12-17 for "airline miles loyalty program worth more than airline" returned:
- **Wendover, *How Airlines Quietly Became Banks*: 7.37M views (5 years ago).** It is the canonical take on our premise.
- **WSJ, *Why Airlines Can't Survive Without Loyalty Programs*: 1.39M (2 years ago).**
- At least **ten channels created in the last ~5 months** with near-identical titles, each between 2 and 226 views:
  - "Why Airline Miles Are Worth More Than the Airlines"
  - "Why Your Airline Miles Are Worth More Than the Airline"
  - "Why Airline Miles Are Worth More Than the Planes"
  - "An Airline Is a Loyalty Program With Planes Attached"
  - "The Economics of Loyalty Programs: How Frequent Flyer Miles Outvalue Entire Airline Fleets"
  - and others
  - These carry the hallmarks of templated, mass-produced channels (generic names such as "Moat and Margin", "Capital Autopsy", "Pocket Margin" and "Ledger Chronicle", tiny view counts, the same framing).

**Implications:**
1. Our working title family ("The Airline That Became a Bank", "worth more than the airline") sits **inside the slop cluster and next to a 7M-view incumbent**. It would read as a copy to viewers and to any similarity-based classifier.
2. The part nobody else has is **the 2020 loan itself**: the Cayman box, members' names pledged as collateral, the daily sweep, "shutting the program down is a default", and the $26B copycat wave. Those come from primary documents, which the slop channels don't read.
3. Repackage ep01 around the deal and the viewer's stake. Candidates are in HOUSE_CRAFT §1.4.

---

## Sources

**Data pulled 2026-12-17 (public YouTube pages, read only):**
- Channel `/videos` pages: `@ModernMBA`, `@casual_economics`, `@Wendoverproductions`, `@johnnyharris`, `@PolyMatter`, `@HowMoneyWorks`, `@EconomicsExplained`, `@PBoyle`, `@companyman114`, `@MagnatesMedia`, `@BusinessCasual`, `@LEMMiNO`, `@OverSimplified`, `@HistoriaCivilis`, `@FallofCivilizations`, `@KingsandGenerals`, `@MustardChannel`, `@megalomedia`, `@TheMoneyStoryMedia`, `@Finaius`, `@JamesJani`, `@Asianometry`, `@WallStreetMillennial`, `@LogicallyAnswered`, `@SunnyV2`, `@Moconomy`.
- The WSJ playlist `PLqQNt9DP_BNBKa8ss5ROk2wLYl9JUdeYS`.
- Search pages for ColdFusion, Company Man, Fall of Civilizations, the ep01 topic, and "untold story" business documentaries.

**Cited:**
- YouTube Help, mid-roll ad breaks: https://support.google.com/youtube/answer/6175006
- Wendover / Sam Denby, Oxford Union interview summary: https://summify.io/discover/wendover-productions-sam-denby-interview-at-the-oxford-union-_q8k3q
- Johnny Harris maps: https://aescripts.com/learn/making-maps-for-johnny-harris---volcanoes ; https://rosetta.to/u/johnnyharris/how-i-make-my-maps
- Patrick Boyle: https://www.patreon.com/PatrickBoyleOnFinance/about ; https://creatordb.app/creatorstats/pboyle/
- ColdFusion: https://www.tubefilter.com/2017/10/19/youtube-millionaires-cold-fusion-tv/ ; https://rosetta.to/u/coldfusion/topic/music-production
- Magnates Media profile: https://creatordb.app/creatorstats/magnatesmedia/
- LEMMiNO Q&A summaries: https://rosetta.to/u/lemmino/3-000-000-q-a ; https://rosetta.to/u/lemmino/5-000-000-q-a
- Fall of Civilizations: https://podcasts.apple.com/us/podcast/id1449884495 ; https://www.imdb.com/title/tt12384722/plotsummary
- Kings and Generals: https://asterman.org/works/creating-videos-for-the-kings-and-generals-youtube-channel ; https://becomeviral.com/blog/kings-and-generals-case-study
- Historia Civilis reception: https://tildes.net/~humanities.history/lm9/the_trial_of_charles_i_1649
- Modern MBA: https://www.patreon.com/c/modernmba
- Paddy Galloway on storytelling over retention tricks: https://blog.youtube/creator-and-artist-stories/creator-insider-paddy-galloway-youtube-ab-testing-ask-studio/ ; https://podcast.creatorscience.com/paddy-galloway/
- Creator Hooks (Jake Thomas), title emotions curiosity/desire/fear across ~1,000 titles: https://podcast.creatorscience.com/jake-thomas-2/
