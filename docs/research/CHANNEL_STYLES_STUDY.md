# Channel Styles Study: what a small, mostly-automated studio can do at a high level

*Research date: 2026-12-15. Method: web search only. WebFetch could not reach support.google.com, tubefilter.com or thenextweb.com from this session, so YouTube policy wording comes from press coverage of the help pages, not from the pages themselves. Subscriber counts come from third-party trackers (vidIQ, Social Blade, CreatorDB) and are approximate. The descriptions of each channel's look are my own analysis of well-known channels; I did not download or watch any video.*

---

## 0. The short version

1. **"Faceless" is no longer the dividing line. Sameness is.** YouTube's rule targets content that is "generic, repetitive, or template-based". AI use alone does not break it. The January 2026 purge removed channels that were *templated at scale*, and YouTube's cluster-detection reportedly removes groups of channels that share one template. Our risk is not "we use AI". Our risk is "every video looks like the last one and like 5,000 other channels". The cure is real editorial work you can see on screen: sources, documents, maps, data, argument.
2. **The look AI slop copies is the flat Kurzgesagt-vector look and the Fern-style dim 3D diorama.** Both are now strongly linked with slop in viewers' minds. Kurzgesagt itself was wrongly flagged by YouTube's AI-slop detection in 2025-26. If we copy those looks with AI we compete in the most crowded lane, carry the most audience suspicion, and have the highest classifier risk.
3. **Our real advantage is not image generation. It is three other things:** (a) free, high-resolution archives (LoC, NARA, NASA, Smithsonian OA, museum paintings, patent and HAER drawings) that most slop channels never touch; (b) code-driven motion graphics (Remotion/Manim) that turn real data and real documents into precise, consistent, branded visuals; (c) LLM research that can carry far more sourcing than a typical faceless channel. AI imagery should be the **glue**: stylised, clearly non-photoreal plates and transitions. It should not be the star.
4. **Audiences accept AI that is stylised, clearly illustrative, supportive and disclosed. They reject AI that is photoreal, used for "evidence", shows faces, or covers serious topics.** Aronofsky's photoreal AI series *On This Day…1776* reportedly got about 96% dislikes among viewers who rated it.
5. **Ranked shortlist** (details in section 5):
   1. **Paper-trail business and financial history.** Documents, filings, newspaper clippings and data, with editorial illustration plates.
   2. **Map-and-data geopolitics and economics.** Cartographic explainers built from open geodata in Remotion.
   3. **Blueprint history of engineering and technology.** Patent drawings, HAER/HABS measured drawings, NASA archives and Manim-style diagrams.
   4. **Painted history.** Public-domain museum paintings in 2.5D parallax, campaign maps, and AI gap-fill painted strictly in the same style.
   5. **Space and Earth science from NASA imagery.** Real mission imagery, Manim and data visuals.
   6. **(Conditional) Locked-style illustrated explainer.** Only with a trained house LoRA and a hand-built art bible. It has the highest ceiling but also the highest slop and classifier risk.
   - **Do not build:** sleep-history marathons, Fern-clone 3D, photoreal "reconstructions" of real people or events, Infographics-Show-style character cartoons, or anything that publishes daily from one template.

---

## 1. Successful channels whose visuals are mostly not filmed

| Channel | Subs (approx., late 2026) | Visual makeup (observational) | Team / notes |
|---|---|---|---|
| Kurzgesagt – In a Nutshell | ~25.6–25.8M | 100% custom flat vector illustration with a strict palette and shape grammar, dense animation, bespoke sound design (Epic Mountain) | Large studio. "1,200 hours" per video; ~100 hours of fact-checking ([kurzgesagt.org](https://kurzgesagt.org/youtube/), [Kottke](https://kottke.org/20/02/how-to-make-a-kurzgesagt-video-in-just-1200-hours)) |
| Fern | ~5.1M (CreatorDB, Jul 2026; trackers disagree) | Dark, moody 3D dioramas with low-poly-ish figures and slow camera moves. The channel describes itself as "armchair documentaries". "Made by Simplicissimus" (German studio) | Professional studio. Its look is now massively cloned by AI tutorials ("Fern-style with AI, no Blender") ([CreatorDB](https://creatordb.app/creatorstats/fern-tv/), [Recapio](https://recapio.com/digest/top-5-ai-tools-to-make-3d-documentary-like-fern-no-blender-by-scalingwcontent)) |
| RealLifeLore | ~7.9M, ~2.0B views, 510 videos | Animated maps (GEOlayers/After Effects), satellite imagery, stock, data overlays | Small team ([vidIQ](https://vidiq.com/youtube-stats/channel/@reallifelore/videos/), [aescripts](https://aescripts.com/learn/why-china-is-shrinking-very-fast)) |
| Johnny Harris | ~8.0M | Filmed host *plus* signature map animation (GEOlayers), archival maps, paper-texture collage | Host-led, so not replicable as-is. His map and archival layer is the part we can learn from ([vidIQ](https://vidiq.com/youtube-stats/channel/@johnnyharris/videos/), [aescripts](https://aescripts.com/learn/how-johnny-harris-makes-maps)) |
| Wendover Productions | ~4.9M, 850M views | Clean vector motion graphics, maps, diagrams, some stock | Writers, animators and researchers on staff ([vidIQ](https://vidiq.com/youtube-stats/channel/@wendoverproductions/videos/)) |
| 3Blue1Brown | ~8.8M | Manim (code-generated math animation): black background, a signature blue/brown palette, "pi creatures" | Shows a code-driven visual identity scaling to 8.8M ([vidIQ](https://vidiq.com/youtube-stats/channel/@3blue1brown/)) |
| LEMMiNO | ~5.9M (slow uploads) | Near-monochrome minimal 3D/motion design, heavy typography, documents and archival | Solo or near-solo, extremely high craft |
| Epic History | ~3.2M, 446M views | Campaign maps, public-domain battle paintings, period engravings, unit icons | The closest existing model of "museum paintings + maps" ([vidIQ](https://vidiq.com/youtube-stats/channel/@epichistorytv/)) |
| Kings and Generals | ~4.2M, 1.1B views | Custom 2D strategy-map animation, illustrated commanders, paintings | Team of animators and writers ([OutlierKit](https://outlierkit.com/channel/kingsandgenerals)) |
| Historia Civilis | ~1.09M, 162M views, only 89 videos | Ultra-minimal: coloured squares on flat maps, text labels | Shows that a radically simple but **consistent** style plus great scripts wins ([vidIQ](https://vidiq.com/youtube-stats/channel/@historiacivilis/)) |
| OverSimplified | ~10M | Hand-drawn cartoon characters and comedy | Character comedy. We would need to make humans, which is a hard no for us |
| Simple History | ~5.1M, 1.7B views, 1,424 videos | Flat vector cartoon soldiers, high volume | A volume model ([vidIQ](https://vidiq.com/youtube-stats/channel/@simplehistory/)) |
| The Armchair Historian | ~2.5M | 2D animated maps and figures | Its creator has spoken publicly about demonetisation and burnout ([TheGamer](https://www.thegamer.com/armchair-historian-quits-youtube-demonetized/)) |
| The Infographics Show | ~15.5–16M | Template cartoon characters, extremely high volume | Studio "content factory" |
| MagnatesMedia | ~1.86M, 195M views (inactive ~9 months in 2026) | Stock and archival news footage, headline and document cards, dramatic scoring | ([vidIQ](https://vidiq.com/youtube-stats/channel/@magnatesmedia/about/), [CreatorDB](https://creatordb.app/creatorstats/magnatesmedia/)) |
| Economics Explained | ~2.89M, 386M views | Stock footage plus charts and occasional host | ([vidIQ](https://vidiq.com/youtube-stats/channel/@economicsexplained/)) |
| ModernMBA | ~0.8M (older figure) | Clean slide-like graphics, logos, financial charts, screen captures | ([OutlierKit](https://outlierkit.com/channel/modernmba)) |
| Business Casual | ~1.1M, ~103M views; top video "Rockefeller…" 5.6M | Business history documentaries (style claims unverified) | ([OutlierKit](https://outlierkit.com/channel/businesscasual)) |
| PolyMatter | ~1.9M | Polished flat vector motion graphics, maps, charts | ([Social Blade](https://socialblade.com/youtube/handle/polymatter/achievements)) |
| Asianometry | ~0.8–1M | Archival photos, documents, simple charts, calm narration. **One man, still had a day job** | The strongest evidence that sourced archival stills plus a great script beats production value ([Stratechery](https://stratechery.com/2025/an-interview-with-jon-yu-about-youtube-and-making-semiconductors/), [CreatorDB](https://creatordb.app/creatorstats/asianometry/)) |

### AI-heavy channels 2024–2026: wins and failures
- **"Boring History" / sleep-history wave** (Sleepless Historian, ~600–700K subs; History Before Sleep; Boring History Bites; The Snoozetorian). These are multi-hour AI-narrated slideshows of AI images, often inaccurate. They earn real money: Fortune reports one operator making ~$700K a year, with videos costing ~$60 each ([Fortune](https://fortune.com/2025/12/30/ai-slop-faceless-youtube-accounts-adavia-davis-user-generated-content/), [404 Media](https://www.404media.co/ai-generated-boring-history-videos-are-flooding-youtube-and-drowning-out-real-history/)). They are also exactly what the "inauthentic" rule describes. A marketing source, which I could not verify, claims Boring History was demonetised after earning $170K. Historians publicly call the genre "a slideshow of crappy AI images". **Verdict: a profitable short-term arbitrage that destroys a brand. Avoid.**
- **Fake AI trailers** (Screen Culture and KH Studio, >2M subs, >1B views combined). Demonetised in early 2025 and **terminated in December 2025** for spam and misleading metadata ([TheWrap](https://www.thewrap.com/industry-news/tech/youtube-terminates-screen-culture-kh-studio-over-ai-fake-movie-trailers/)).
- **January 2026 sweep:** 16 channels with ~35M subscribers and 4.7B views terminated or wiped, following Kapwing's "AI Slop Report", which found 278 slop channels with 63B views and ~$117M a year among trending channels ([Kapwing](https://www.kapwing.com/blog/ai-slop-report-the-global-rise-of-low-quality-ai-videos/), [IBTimes](https://www.ibtimes.co.uk/youtube-cracks-down-ai-generated-content-1800213)). Fstoppers reports a Google cluster system that removed 130,000 channels in 50,000 template clusters over six months ([Fstoppers](https://fstoppers.com/artificial-intelligence/how-google-machine-terminated-130000-ai-slop-youtube-channels-six-months-903645), secondhand).
- **Collateral damage:** human-made faceless channels report being caught. **Kurzgesagt** said YouTube's automated detection wrongly treated its human-made video as AI slop, and it pulled and re-uploaded the video ([Kotaku](https://kotaku.com/youtube-mistakenly-penalizes-popular-science-channel-kurzgesagt-for-ai-generated-slop-2000722702), [Dexerto](https://www.dexerto.com/youtube/youtubes-ai-slop-detector-incorrectly-targets-kurzgesagt-as-other-creators-fear-same-fate-3395930/)). Commentators noted that the flat vector look is precisely what slop imitates.
- **Prestige AI also flops:** Darren Aronofsky and DeepMind's *On This Day…1776* used photoreal AI history. Reviewers singled out uncanny faces and floaty motion, and one source reports ~96% dislikes ([Digital Trends](https://www.digitaltrends.com/movies/darren-aronofskys-ai-generated-series-faces-harsh-backlash-online/), [PetaPixel](https://petapixel.com/2026/02/02/darren-aronofsky-debuts-ai-generated-series-on-the-american-revolution/)). Lesson: **even with unlimited budget, photoreal AI people in a documentary reads as fake.**

I found no well-documented, clearly *premium* long-form documentary channel built mainly on AI imagery that has an obviously positive reputation. That absence is itself a finding. The AI-heavy channels that win on numbers win on volume and sleep or ambient use, not on brand or quality.

---

## 2. What makes each style look premium, and what makes imitators look cheap

**A. Illustrated explainer (Kurzgesagt, PolyMatter, Wendover)**
- *Premium:* a closed visual vocabulary (one stroke-free shape language, a fixed palette of ~8–12 colours, consistent light direction, recurring characters or icons). Every frame is *designed for the sentence being spoken*: the visual makes a claim, it does not decorate. A new visual idea lands every 2–4 seconds, with continuous micro-motion (parallax, easing, secondary animation). Custom score and sound effects on every motion. Typography is used sparingly and set well.
- *Cheap:* AI images of varying styles in one video (different line weights, lighting, colour temperatures). "Generic sci-fi glow" frames unrelated to the narration. Ken Burns zoom as the only motion. Garbled AI text inside images. Six-fingered or uncanny characters. Stock music bed with no sound effects.

**B. Map-driven geopolitics (RealLifeLore, Johnny Harris, Wendover, Epic History, Historia Civilis)**
- *Premium:* accurate geodata. A muted base map with one or two accent colours carrying the argument. Animated borders, routes and fills that *reveal information step by step*. Labels set in a good sans with halos. 3D terrain or satellite plates for establishing shots. Archival maps intercut as "evidence". Historia Civilis shows that even squares on a flat map look premium when consistent and precise.
- *Cheap:* wrong borders, default Google Earth flyovers, rainbow choropleths, unreadable labels, and maps used as wallpaper while the narration talks about something else.

**C. Painted or archival history (Epic History, Fall of Civilizations, Kings and Generals)**
- *Premium:* real paintings and engravings, high-resolution, cropped like cinematography (details, slow push-ins). Parallax separation of foreground figures. Consistent grade (warm varnish, film grain). Maps between narrative beats. Ambient sound beds (wind, crowd, steel). Long but well-paced narration.
- *Cheap:* AI "paintings" with plastic skin, symmetrical model faces, anachronistic armour and costumes (archaeologists flag this bias: [archaeolog](https://archaeolog.substack.com/p/should-we-use-ai-image-generators)), mixed art styles, and watermark-laden low-res Google images.

**D. Business and corporate-collapse breakdowns (MagnatesMedia, ModernMBA, Business Casual, Asianometry, Coffeezilla's document layer)**
- *Premium:* **documents as visuals**: highlighted lines in SEC filings, court documents and newspaper clippings with paper texture, shadows and real typesetting. Clean financial charts with one accent colour. Logo and product archives. Timeline devices. A tight, suspense-driven score.
- *Cheap:* endless generic stock (handshakes, glowing stock tickers), AI "businessman" images, charts with default Excel styling, all-caps red-arrow thumbnails.

**E. Science and data (3Blue1Brown, Kurzgesagt, space channels)**
- *Premium:* real imagery (NASA and ESA) where it exists. Mathematically correct animation (Manim). Explanatory diagrams that build up. Restrained palette on black or deep navy. Equations and labels that animate in sync with speech.
- *Cheap:* AI "space art" that is physically wrong (impossible planets, wrong scales) and stock nebula loops.

**F. 3D diorama (Fern, LEMMiNO-lite)**
- *Premium:* consistent modelled worlds, careful lighting, deliberate camera language, real sound design.
- *Cheap (the AI Fern clone):* image-to-video wobble, morphing geometry, inconsistent characters between shots, and the same dim teal-orange grade as thousands of clones.

**Cross-cutting markers of premium quality**
1. **One art bible per channel**: palette hex codes, two typefaces, grain/texture overlay, frame ratios, motion easing curves, sound palette.
2. **Frame density with purpose**: a new visual every ~3–6 seconds, each tied to a specific spoken claim.
3. **Real evidence on screen** (documents, maps, data, archival photos with captions and credits).
4. **Sound design**, not just a music bed.
5. **Typography as brand**: a signature title-card system.
6. **Variety across videos** (different structures, hooks, visual set pieces). This is also the defence against the "template-based" rule.

---

## 3. YouTube monetisation and AI policy (2025–2026)

**Inauthentic content (YPP):**
- **15 July 2025:** "repetitious content" was renamed **"inauthentic content"**: content that is "mass-produced or repetitive". YouTube called it a "minor update"; the reused-content policy was unchanged. Examples cited were channels uploading narrated stories or slideshows with only superficial differences and the same narration ([Search Engine Journal](https://searchenginejournal.com/youtube-targets-mass-produced-content-in-monetization-update/550337/), [Social Media Today](https://www.socialmediatoday.com/news/youtube-clarifies-monetization-update-inauthentic-repeated-content/752892/), [Plagiarism Today](https://www.plagiarismtoday.com/2025/07/08/youtube-targets-inauthentic-content/)).
- **16 July 2026 clarification** listed three non-monetisable types: (1) **generic, repetitive or template-based content**; (2) **off-putting or distressing content**; (3) **AI personas discussing sensitive topics** (reported examples: health, finance). YouTube has not defined what counts as "too much", and observers warn that basic AI voiceovers or templates could get caught ([TechCrunch](https://techcrunch.com/2026/07/20/youtube-clarifies-policies-around-ai-slop-and-upsetting-videos/), [Android Headlines](https://www.androidheadlines.com/2026/07/youtube-monetization-rules-ai-slop-inauthentic-content.html), [Moneywise](https://moneywise.com/news/top-stories/youtube-ai-slop-inauthentic-content-monetization-rules), [Gizmodo](https://gizmodo.com/youtube-cracks-down-on-off-putting-content-and-ai-slop-2000787956)).
- **Neal Mohan's January 2026 letter:** reducing "AI slop" is a 2026 priority, building on spam and clickbait systems. AI stays "a tool for expression, not a replacement" ([Bloomberg](https://www.bloomberg.com/news/articles/2026-01-21/youtube-ceo-says-battling-ai-slop-a-top-priority-in-2026), [Variety AU](https://au.variety.com/2026/digital/global/youtube-channels-using-ai-tools-reduce-slop-neal-mohan-letter-32190/)).
- Enforcement is **channel-level** (YPP removal) and increasingly **cluster-level** (shared templates across channels).

**Disclosure ("altered or synthetic content")** ([YouTube Help 14328491](https://support.google.com/youtube/answer/14328491), [YouTube blog](https://blog.youtube/news-and-events/disclosing-ai-generated-content)):
- Disclosure is required when content is **realistic** and a viewer could mistake it for a real person, place or event: realistic likenesses, altered footage of real events, generated realistic scenes.
- Disclosure is **not** required for clearly unrealistic or animated content, or for minor edits (colour, lighting, beauty filters, background blur).
- **Disclosing does not by itself reduce reach or monetisation.** YouTube may apply labels itself (for example from C2PA metadata), and those labels may be locked.
- Separate spam and deceptive-practices rules cover misleading metadata, which is what got the fake-trailer channels terminated.

**What this means for us in practice**
- **Allowed:** AI-assisted research and scripting, TTS narration, stylised AI illustration, AI-animated plates, as long as each video shows real editorial value and the channel's output varies.
- **Dangerous:** fixed-template videos published at high cadence; the same structure, voice, visuals and length every time; slideshow plus TTS with thin scripts; AI "personas" presenting finance or health; photoreal AI of real people or events (which also needs disclosure and draws backlash); misleading titles.
- **Defensive practices:** a visible human editorial voice (a named narrator or host identity, even if voice-only); on-screen citations and documents; per-video bespoke visual set pieces; varied formats (deep dives, shorter explainers, series); a published-sources description; a modest cadence (1–2 long-form a week per channel at most). Tick "altered content" whenever an AI image could be mistaken for a real photo. Better still, **never make one that could be**.

---

## 4. Audience sentiment toward AI visuals in non-fiction

- **Reuters Institute, *Generative AI and News Report 2025*** (six countries): only 12% are comfortable with fully AI-made news and 21% with a "human in the loop", against 43% for human-led work with AI help and 62% for fully human work ([report](https://users.ox.ac.uk/~polf0572/publication/generative-ai-and-news-report-2025/)). Reuters Institute / CRAFT work found AI is **acceptable for supporting, stylised images but not realistic depictions, especially on war and politics**.
- **University of Amsterdam focus groups** (reported by Nieman Lab, November 2025): participants separated **illustrations from photorealistic imagery**. They accepted AI more for soft topics, wanted explicit labels, and could not reliably spot AI images ([Nieman Lab](https://niemanlab.org/2025/11/audiences-doubt-the-benefits-of-ai-generated-imagery-in-news-are-worth-the-risks-new-study-finds)).
- **Animoto 2026** (vendor survey, small sample): 83% say they have spotted AI video, through robotic gestures, unnatural voices and flat emotion. 36% say AI lowers brand trust ([BusinessWire](https://www.businesswire.com/news/home/20260121875037/en/83-of-Consumers-Can-Spot-AI-Videos-36-Say-It-Lowers-Brand-Trust-According-to-Animotos-New-Report)).
- **Documentary industry norm:** the **Archival Producers Alliance** guidelines (endorsed by the IDA and others) centre on transparency. Do not let GenAI pose as primary-source material. Disclose to viewers (labels or watermarks). Keep a "cue sheet" log of AI use ([PBS Standards](https://www.pbs.org/standards/blogs/standards-articles/archival-producers-alliance-develops-guidelines-for-ai-use-in-documentaries), [MIT Open DocLab](https://opendoclab.mit.edu/presents/archival-producers-alliance-apa-best-practices-use-generative-ai-documentaries/)).
- **Creator and community sentiment:** Kurzgesagt's "AI Slop Is Killing Our Channel" (October 2025) set the tone for the educational audience: "human-made" is now a selling point. History audiences are especially hostile to inaccurate AI history ([404 Media](https://www.404media.co/ai-generated-boring-history-videos-are-flooding-youtube-and-drowning-out-real-history/)).

**Accepted:** stylised or painterly illustration that is obviously not a photograph; conceptual and metaphor art; labelled reconstructions of places or objects ("artist's reconstruction"); AI used to animate or upscale real archival material when disclosed; abstract backgrounds and transitions.
**Rejected:** photoreal "footage" of historical events; AI faces of real people; AI images presented as photos or evidence; generic AI-face thumbnails; uncanny motion; errors a knowledgeable viewer can spot (anachronisms, wrong maps); robotic narration.

---

## 5. Ranked shortlist

Scores are 1–5, where 5 is best for us. "Risk" is inverted: 5 means lowest risk. RPM figures are third-party estimates and vary widely. AIR Media-Tech (300 channels, May 2025–May 2026, Studio data) gives a median Education/Science RPM of **$10.22**, and Business/Finance **$2.01** on a small sample. Vendor ranges are Personal Finance $4–25, History/Documentary $5–14, Science/Space $6–14 ([AIR](https://air.io/en/air-data-findings/how-much-does-youtube-really-pay-in-2026-real-rpm-data-from-300-channels), [vidIQ](https://www.vidiq.com/blog/post/most-profitable-youtube-niches)). Treat RPM as "finance/business ≥ science ≥ history > general entertainment", with wide variance.

| # | Style | Quality ceiling with our tools | Demand / RPM | Competition (5 = low) | Differentiation | Cost per video (5 = cheap) | Risk (5 = low) | Total |
|---|---|---|---|---|---|---|---|---|
| 1 | Paper-trail business and finance history | 5 | 5 | 3 | 4 | 4 | 4 | **25** |
| 2 | Map-and-data geopolitics and economics | 5 | 4 | 2 | 3 | 4 | 5 | **23** |
| 3 | Blueprint history (engineering and technology) | 5 | 4 | 4 | 5 | 4 | 5 | **27** |
| 4 | Painted history (museum art + maps) | 4 | 3 | 3 | 4 | 4 | 4 | **22** |
| 5 | Space and Earth science from NASA imagery | 4 | 4 | 3 | 3 | 4 | 4 | **22** |
| 6 | Locked-style illustrated explainer (house LoRA) | 3 | 4 | 1 | 2 | 3 | 2 | **15** |

On the raw total, Blueprint scores highest. I still rank Paper-trail first because its demand and RPM upside is larger and better proven by MagnatesMedia, ModernMBA and Coffeezilla audiences. Blueprint is the strongest *differentiator* and the best second channel, or the best first one if we value low competition over RPM.

Below, "plate" means a full-frame illustrated image. Ratios are share of screen time.

### 1. Paper-trail business and finance history ("how X really happened / collapsed")
*Comparables:* MagnatesMedia, ModernMBA, Business Casual, Asianometry, and Coffeezilla's document layer.
*Why it fits:* the visual evidence is **public and free**: SEC EDGAR filings, court documents (PACER/RECAP), LoC Chronicling America newspapers (pre-1963), patent drawings, archival ads (LoC, Internet Archive), Wikimedia Commons logos and photos. These make the "receipts" aesthetic credible, and slop channels skip it. AI never has to depict a real person; we show their **documents and words** instead.
*Visual recipe:*
- **Palette:** off-white paper (#F2EEE6), ink black (#151515), one signal colour (highlighter amber #F5B700 or "audit red" #C8102E), a cool slate for charts (#3A4A5C). Subtle paper grain and soft drop shadows on every document.
- **Typography:** a serif for headlines and pull-quotes (e.g. Source Serif / Newsreader), a grotesk for data (Inter / IBM Plex Sans), a mono for figures and filing IDs (IBM Plex Mono). All set in Remotion, never inside AI images.
- **Beat types:**
  - *Hook / cold open:* a document zoom. A filing page sits on a dark desk surface, the camera pushes in and a highlighter sweeps one damning line.
  - *Context:* archival newspaper clippings arranged as a collage on a corkboard or desk, with 2.5D parallax.
  - *Money beats:* Remotion charts (line or bar, one accent colour), animated counters, and a "ledger" device where line items reveal one by one.
  - *Mechanism beats:* clean isometric or flat diagram of the scheme (entity boxes, arrows, money flow). Code-generated, never AI.
  - *Atmosphere / transition:* AI **editorial illustration plates** in one locked style: limited-palette risograph or engraved-ink editorial illustration of *objects and places* (a trading floor at night, an empty factory, a stack of cash). **No real faces.** Unnamed figures only as silhouettes or from behind.
  - *Quote beats:* a full-screen pull-quote card with attribution and source line.
- **Ratio:** ~40% documents and archival, ~30% data and diagrams, ~20% AI editorial plates, ~10% title and quote cards.
- **Thumbnail:** one hero document or object with a single highlighted phrase, a 2–4 word title in heavy serif, and a red or amber accent. Optionally a public-domain or CC photo of the company or product. No AI faces.
- **Cost:** low (research-heavy, render-cheap). **Risk:** defamation, so be careful: cite filings and avoid assertion beyond the record. Finance "AI persona" risk is avoided by framing as history and journalism, not advice.

### 2. Map-and-data geopolitics and economics
*Comparables:* RealLifeLore, PolyMatter, Wendover, Johnny Harris (map layer), Historia Civilis.
*Why it fits:* Natural Earth, OpenStreetMap, NASA Blue Marble and VIIRS night lights, SRTM elevation, World Bank and OWID data are all free. The maps are code-rendered in Remotion (d3-geo / deck.gl) and can be pixel-perfect.
*Visual recipe:*
- **Palette:** deep navy ocean (#0E1A2B), desaturated land (#2B3440 dark mode, or parchment #E9E2D0 light mode), one or two accent colours for the subject country or route (signal orange #FF6B35, cyan #3EC1D3). Thin white borders at 60% opacity.
- **Type:** a condensed grotesk for labels (e.g. Barlow Condensed / Inter Tight) with halo, all caps for countries, sentence case for cities.
- **Beats:**
  - *Establishing:* NASA satellite or night-lights plate with a slow 3D terrain camera (DEM displacement).
  - *Argument:* the flat map highlights, borders draw on, routes animate with a moving head.
  - *Numbers:* small-multiple charts docked to the map.
  - *History asides:* archival maps (LoC Geography & Map Division, David Rumsey CC) with parallax.
  - *Human texture:* LoC and NARA photos for historical subjects, or stylised AI illustrations of landscapes and infrastructure (ports, pipelines). Never AI people.
- **Ratio:** ~55% maps, ~20% data, ~15% archival and satellite, ~10% AI plates.
- **Thumbnail:** a bold single-country or region map, cropped dramatically, in a flat accent colour on dark, plus one arrow or line and ≤3 words. This format is well tested by RealLifeLore and PolyMatter.
- **Risk:** low. **Competition:** high, so differentiate with *better data* (original analysis) and a signature map look.

### 3. Blueprint history: engineering, technology and infrastructure
*Comparables:* Asianometry, Practical Engineering (filmed), Real Engineering (partly), and LEMMiNO's aesthetic.
*Why it fits:* the most under-exploited archives anywhere: **USPTO patent drawings** (public domain), **LoC HABS/HAER/HALS measured drawings** (hundreds of thousands of public-domain, high-resolution architectural and engineering drawings), NASA technical reports and photos, Smithsonian OA objects in 3D, and Internet Archive manuals and trade catalogues. These look premium out of the box and almost no one uses them systematically. Manim and Remotion handle the mechanisms.
*Visual recipe:*
- **Palette:** cyanotype blueprint (#0B3D91 ground, #E8F1FF line) alternating with drafting-paper cream (#F4F0E6) with graphite (#2E2E2E). Accent safety orange (#FF7A00).
- **Type:** a technical mono or DIN-style font (e.g. JetBrains Mono / Barlow) with dimension-line callouts. Title cards styled like a drawing title block (sheet number, date, "DRAWN BY").
- **Beats:**
  - *Hook:* an extreme close-up of a patent figure, then a pull-out to the full sheet.
  - *How it works:* the drawing "comes alive". Vector-traced parts animate (Manim or Remotion), exploded views and flow arrows.
  - *History:* LoC and NARA photos of construction sites with captions and dates.
  - *Scale:* data comparisons.
  - *Atmosphere:* AI plates in a *technical-illustration* style (cutaway, isometric, ink-and-wash) of machines and places, clearly illustrative.
- **Ratio:** ~40% primary drawings and archival photos, ~35% code-animated diagrams, ~15% data, ~10% AI plates.
- **Thumbnail:** blueprint-blue background with one iconic object drawing in white line, one orange circle or callout, ≤3 words. Instantly recognisable as a series.
- **Why #1 on total:** low competition, highest differentiation, low policy risk, strong science/tech RPM.

### 4. Painted history (narrative history with museum art)
*Comparables:* Epic History, Fall of Civilizations, Kings and Generals (map layer).
*Why it fits:* Met, Rijksmuseum, NGA, Smithsonian, Wikimedia and Europeana hold millions of public-domain paintings and engravings at very high resolution. Depth-map 2.5D parallax makes them cinematic. AI fills only the gaps (a place or event with no painting), **in a matched oil-painting style, landscapes and architecture only, labelled "illustration"**.
*Visual recipe:*
- **Palette / grade:** warm varnish (lift blacks to #1A140F, amber highlights), 35mm grain, slight vignette. Maps in an aged-parchment style (#E6D8B5 land, #6B8FA3 sea, iron-gall ink borders, red-ochre army arrows).
- **Type:** classical serif (e.g. Cormorant / EB Garamond) for chapter cards with Roman numerals, small-caps for place names.
- **Beats:**
  - *Chapter card:* a painting detail with the title.
  - *Narrative:* slow parallax push-ins on painting details (a face *in the painting* is fine: it is real art, not generation).
  - *Campaign:* map animation.
  - *Primary sources:* letters and manuscripts on a parchment card with the translation overlaid.
  - *Gap-fill:* AI "painted" landscape or architecture plates in a LoRA trained on the same school or period.
- **Ratio:** ~50% public-domain art, ~25% maps, ~10% manuscripts and objects, ~15% AI gap-fill.
- **Thumbnail:** one dramatic painting crop (a real painting) with a 2–3 word title in serif and a red accent stroke.
- **Risks:** accuracy (history audiences are expert and hostile to errors) and the AI anachronism bias. Keep AI to non-figurative plates.

### 5. Space and Earth science from NASA imagery
*Comparables:* 3Blue1Brown (Manim identity), Kurzgesagt (topics), and the many astronomy channels.
*Why it fits:* NASA, ESA (mostly CC BY-SA), JPL, Hubble/JWST and NOAA imagery is public and stunning. Manim covers the physics; Wan 2.2 can gently animate real stills. The only AI need is concept art for things never photographed, labelled "artist's concept" (the norm NASA itself follows).
*Visual recipe:*
- **Palette:** true black (#000000), cool white type, one accent per series (JWST gold #D4A017, or ice cyan #7FDBFF).
- **Type:** geometric sans (e.g. Space Grotesk) with thin rules.
- **Beats:** real image reveals (slow zoom into JWST fields), Manim diagrams for orbits and scales, data charts, and "artist's concept" AI plates in a consistent painterly-scientific style.
- **Ratio:** ~50% real mission imagery, ~30% Manim and data, ~20% labelled concepts.
- **Thumbnail:** one real astronomical image, high contrast, ≤3 words.
- **Risk:** low. **Competition:** moderate to high, and accuracy is critical.

### 6. (Conditional) Locked-style illustrated explainer
Viable only with a **custom-trained house LoRA** (a style no one else has), a strict art bible, Remotion doing all text and motion, and AI used only for still plates that are then composited and rigged. The ceiling is lower than Kurzgesagt-tier because character consistency and acting remain weak. The audience and classifier association with slop is the strongest of all six. Use this as a *secondary layer* inside styles 1–5, not as a channel.

### Do not build
- Sleep and ambient history marathons: the exact policy target.
- Fern-clone AI 3D: saturated, uncanny, and an imitation of a studio's identity.
- Photoreal AI reconstructions of real people or events: disclosure burden, audience rejection, defamation risk.
- Character-comedy cartoons (OverSimplified, Infographics Show): need human characters and acting.
- Any daily single-template channel network: cluster-termination risk.

---

## 6. Studio-wide quality rules (from this research)

1. **No text inside AI images.** All type comes from Remotion.
2. **No AI human faces, ever.** Silhouettes, hands, objects, places and real art or archival only.
3. **One LoRA or style per channel**, validated against a reference board before any batch. Reject any frame that does not match the palette.
4. **Every claim beat gets evidence or a diagram.** AI plates are limited to ≤20–25% of runtime.
5. **Sound design pass on every video** (whooshes on motion, paper and pen sounds on documents, ambience under paintings).
6. **On-screen source credits** (small caption: "Library of Congress, HAER PA-123") act as both trust signal and authenticity signal.
7. **Vary structure across videos.** Rotate formats (deep dive, explainer, ranked list, "the day that…") to stay clear of "template-based".
8. **Thumbnails:** one subject, ≤3 words, the brand accent colour, real imagery wherever possible. Test up to 3 variants with Test & Compare, which picks winners by **watch-time share, not CTR** ([YouTube Help](https://support.google.com/youtube/answer/13861714)).
9. **Disclose** via the altered-content toggle whenever any frame could pass as a real photo or footage. Add an "Illustrations created with AI; archival sources listed below" line to descriptions (in line with APA practice).
10. **Narration:** one consistent, warm, high-quality voice identity per channel, with human-edited pacing. Robotic or flat TTS is the #1 tell viewers cite.

---

## Data caveats
- Subscriber numbers are third-party and dated July–December 2026.
- RPM numbers are estimates. AIR's finance sample has fewer than 10 channels; vendor blogs often sell courses.
- Earnings figures for AI channels (Fortune, Kapwing) are self-reported or estimated.
- The July 2026 "three categories" wording comes from press summaries. Verify on the YPP policy page (support.google.com/youtube/answer/1311392), which was unreachable from this session.
