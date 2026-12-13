# Thumbnail and title intelligence: principles for original packaging

**Date.** 2026-12-13.

**Purpose.** This document gives agents a working theory of YouTube packaging (thumbnail plus title)
so they can generate several *genuinely different, original* concepts from a video's editorial
thesis. It is not a gallery to imitate. No thumbnail, layout, mascot, palette or type treatment from
any channel is to be reproduced. Channel names appear only as "study only" pointers, consistent with
`docs/research/CHANNEL_IDENTITIES.md`.

**Companion data.** `knowledge/thumbnail_archetypes.json` (20 archetypes, machine-readable).

## Evidence labels and how this was researched

- **[primary]**: YouTube's own help pages, blog or policy text, or a study's own published page.
  In this session `support.google.com`, `routenote.com` and `searchenginejournal.com` could not be
  fetched; the network allowlist blocked them. YouTube help-page content was therefore read through
  web-search extracts of those pages, quoted where possible. The label is
  **[primary, via search extract]**: re-verify against the live page before you rely on exact wording.
- **[secondary]**: trade press, tool vendors' blogs, creator-education writing, and summaries of
  talks or podcasts.
- **[memory]**: design and craft knowledge from training (to June 2026) that wasn't re-verified this
  session. Treat it as craft guidance, not fact.
- **Conflicts** are flagged inline with **CONFLICT:**.
- **No downloads.** No YouTube video or image was downloaded or analysed, in line with
  `knowledge/owner/restrictions.md`.

**Network note for the owner.** To verify the official pages directly, allow `support.google.com`
in the session's network settings.

---

## 1. YouTube's own guidance

### 1.1 Test & Compare (A/B testing of titles and thumbnails)

Source: https://support.google.com/youtube/answer/16391400 ("A/B test titles & thumbnails").
The older thumbnail-only page is https://support.google.com/youtube/answer/13861714.

**What you can test** [primary, via search extract]
- "Creators can test and compare up to 3 different titles and thumbnails."
- A test can vary thumbnails only, titles only, or title+thumbnail combinations.
- Thumbnail testing launched in June 2024 (TechCrunch, 2024-06-12,
  https://techcrunch.com/2024/06/12/youtube-creators-can-test-multiple-video-thumbnails). Title and
  combination testing rolled out globally in late 2025 [secondary: vidIQ
  https://vidiq.com/blog/post/youtube-launches-new-title-testing-tool; SEJ
  https://www.searchenginejournal.com/youtube-title-a-b-testing-rolls-out-globally-to-creators/562571/;
  ppc.land https://ppc.land/youtube-expands-a-b-testing-to-include-titles-alongside-thumbnails/].
- In current Studio the control is reportedly labelled "A/B Testing" [secondary].

**Metric** [primary, via search extract]
- "At the end of the test, the title or combination of title and thumbnail with the highest watch
  time will be shown to all viewers."
- The metric is **watch time share**: the portion of the experiment's watch time attributed to
  viewers who saw each variant. It is **not CTR**. YouTube's rationale is that judging by watch time
  share "will best support creators' growth".
- Implication for us: a variant that wins clicks but loses viewers early can lose the test. An
  honest promise is rewarded twice, once at the click and once in retention.

**Duration** [primary, via search extract + secondary]
- There is no fixed duration in the help text. More visually *different* variants tend to reach a
  result faster. This is one more reason our three candidates must differ in proposition, not
  colour (see Section 5.4).
- Third-party guides report results usually in a few days and up to about two weeks [secondary:
  https://www.toptal.com/creator/post/youtube-thumbnail-ab-testing;
  https://descript.com/blog/article/how-to-ab-test-on-youtube-for-better-video-performance].
- A test can be ended early with "Stop & Set" to pick a variant manually [primary, via search extract].

**Eligibility** [primary, via search extract + secondary]
- Desktop YouTube Studio only.
- The option appears only if the channel has access; this has been tied to advanced features
  [secondary].
- No Shorts.
- Title testing reportedly covers public long-form videos, livestream archives and podcast episodes
  [secondary].
- Some secondary sources say mature or made-for-kids content is excluded. Not verified this session.

**Result states**
- **Winner**: a variant clearly outperformed the others with statistical significance.
- **Performed same / Inconclusive**: no strong difference. The *first uploaded* variant stays as the
  default, and the creator can switch manually.
- **CONFLICT:** older coverage (Descript 2024, the 13861714 page) uses **"Preferred"** for "likely
  better but not significant". Current coverage lists **Winner / Performed same / Inconclusive**.
- **Pipeline rule:** upload our preferred variant *first*, so it stays as the default when a test is
  inconclusive.

**What the tool gives us operationally** [memory + secondary]
- It is the only first-party measurement of *packaging alone* with content held constant. Use it on
  every eligible upload.
- Record in the packaging log: hypothesis, three propositions, result state, and watch-time-share
  split.
- **Hypothesis discipline:** test propositions ("curiosity about the mechanism" vs "stakes for the
  viewer" vs "scale reveal"), not cosmetic changes. An inconclusive result between near-identical
  variants teaches nothing.

### 1.2 YouTube's packaging advice and "CTR vs satisfaction"

**Thumbnail & title tips** (https://support.google.com/youtube/answer/12340300)
[primary, via search extract]
- Make thumbnails that are not "too complex". "Dynamic use of colour and composition can help catch
  the eye but too much can overwhelm it."
- Use the rule of thirds.
- If you add text, "use a font that's easy to read".
- "Make sure your title accurately represents the video. If not, viewers may stop watching, which
  can impact discoverability."

**"Thumbnails: your video's billboard"** (YouTube blog, 2011,
https://blog.youtube/news-and-events/thumbnails-your-videos-billboard-on/) [primary, dated]
- Misleading thumbnails "lead to poor audience engagement and will hurt your channel's performance
  in the long run".

**CTR baselines** (https://support.google.com/youtube/answer/7628154 and the newer "Decoding CTR &
impressions", https://support.google.com/youtube/answer/16767369) [primary, via search extract]
- "Half of all channels and videos on YouTube have an impressions click-through rate that ranges
  between 2% and 10%."
- CTR "will vary based on the type of content, audience, and where on YouTube the impression was
  shown".
- Homepage and broad distribution naturally lower CTR. Channel-page and search (high intent) raise
  it.
- Good CTR and AVD "does not always guarantee high impression growth".

**Creator Insider on CTR** (via Social Media Today,
https://www.socialmediatoday.com/news/youtube-explains-some-common-algorithm-and-video-distribution-queries/581002/;
Tubefilter) [secondary quoting primary]
- A channel's *biggest* videos often have the *lowest* CTR, because they were shown to broad,
  less-targeted audiences.
- CTR and average view duration together are "pretty good indicators" but "don't cover all cases".
- The honest benchmark is "better than your last video".

**Synthesis for agents** [memory, consistent with the above]
- CTR is a *conditional* signal. Optimise for **qualified clicks**: clicks from people the video
  will satisfy. Then measure watch-time share in Test & Compare.
- A package that raises CTR by widening the promise past the content is net-negative. It lowers
  retention and satisfaction surveys, and it can trip the clickbait policy below.

### 1.3 Thumbnail specs

**Add custom thumbnails** (https://support.google.com/youtube/answer/72431) [primary, via search extract]
- **Resolution:** 1280x720 recommended, minimum width 640 px.
- **Aspect ratio:** 16:9 ("the most used in YouTube players and previews").
- **Formats:** JPG, GIF, PNG. The blog also lists BMP.
- **Custom thumbnails** require a verified or eligible account [memory].

**File size**
- **CONFLICT:** most sources, including the archived help page and the YouTube blog, give **2 MB**.
- One recent search extract of the help page gives **2 MB on mobile and 50 MB on desktop**.
- **Pipeline rule:** always export ≤2 MB, which satisfies both readings.

**Studio defaults** [memory]
- Export 1280x720 (or 1920x1080 downscaled master → 1280x720).
- sRGB, JPEG q≈90 or PNG. Check bytes < 2,000,000.
- Keep a 3840x2160 master for future re-crops.

**Safe areas** [memory]
- The duration badge sits bottom-right (about 15% width × 12% height).
- Progress/"watched" bars sit along the bottom edge.
- Hover-preview autoplay *replaces* the thumbnail on desktop home after a moment, so the first
  impression is everything.
- Keep critical content out of the bottom-right corner and the bottom ~6%.

**Display sizes** [memory]
- Thumbnails show anywhere from about 120 px wide (suggested sidebar, TV rows at distance) to about
  360–500 px (home grid, mobile feed), and full-width on mobile search.
- Design for **the smallest render first**. Test at 168x94 and 320x180.

### 1.4 Policy constraints

**Thumbnails policy** (https://support.google.com/youtube/answer/9229980) [primary, via search extract]
- Not allowed: thumbnails that suggest content the video does not contain, plus sexual, violent or
  graphic focal points, and similar.
- **Enforcement:** removal of the thumbnail and possibly a strike. A first offence is usually a
  warning. Severe or repeated offences can end in termination.
- **Borderline (not violative):** YouTube may age-restrict the video or remove the thumbnail without
  a strike.
- **Factors YouTube weighs:**
  - whether sexualised body parts are the focal point
  - whether violent or gory imagery dominates
  - whether the metadata shows intent to shock or disgust

**Spam, deceptive practices & scams** (https://support.google.com/youtube/answer/2801973)
[primary, via search extract]
- "Misleading metadata or thumbnails" means "using the title, thumbnails, description to trick users
  into believing the content is something it is not."

**Egregious clickbait enforcement** (Google blog, India, Dec 2024,
https://blog.google/intl/en-in/products/platforms/strengthening-enforcement-against-egregious-clickbait-on-youtube/)
[primary]
- Stronger enforcement against titles and thumbnails that promise what the video doesn't deliver,
  especially on breaking news and current events.

**AI disclosure** (https://support.google.com/youtube/answer/14328491) [primary, via search extract]
- Using generative AI for a "thumbnail, title or infographic" counts as **production assistance**.
- Realistic altered or synthetic content *in the video* that could be mistaken for real needs
  disclosure.
- **May 2026** (https://blog.youtube/news-and-events/improving-ai-labels-viewers-creators/): labels
  for photorealistic AI content moved to a more prominent position, and automatic detection was
  added. C2PA "fully AI-generated" metadata can make a label permanent.
- **Risk for us:** a photoreal *generated* "documentary" thumbnail that depicts a real event or
  person that didn't look like that is a misleading-thumbnail risk *and* an authenticity risk. For
  real events, prefer authentic photos (rights-cleared) or clearly illustrative styles.

**Inauthentic / "generic or repetitive" content** [primary, via search extract + secondary]
- July 2025: the policy was renamed from "repetitious" to "inauthentic content".
- July 2026 clarification: "Generic or Repetitive Content". It covers content "made with a template
  with little to no variation" and AI content "made with generic templates giving the impression of
  mass production" without original insight. Monetization can be removed channel-wide (TechCrunch
  2026-07-20,
  https://techcrunch.com/2026/07/20/youtube-clarifies-policies-around-ai-slop-and-upsetting-videos/;
  Tubefilter
  https://www.tubefilter.com/2026-07-13/youtube-inauthentic-content-monetization-policy-update/).
- **Packaging implication:** a channel whose thumbnails are visibly one template with the noun
  swapped *signals* mass production. Hold channel identity in a *grammar* (palette, type, lighting
  rule), not in a fixed layout. See Section 2.15.

**Inspiration tab** [primary, via search extract]
- The Studio Inspiration tab, which generated AI ideas, titles and thumbnails, is being deprecated
  from August 2026 in favour of "Ask Studio" (https://support.google.com/youtube/answer/15575509).
- Not a dependency for us.

---

## 2. Principles of compelling thumbnails

Packaging has one job: make the right viewer feel, in roughly a second, *"there is something here I
want, and I don't have it yet"*, and make that feeling true.

Unless marked otherwise, the principles below are [memory]: craft knowledge consistent with the
sources cited.

### 2.1 Curiosity gap: open a loop the video closes
- Show the *consequence* without the cause, the *answer* without the question, or the *anomaly*
  without the explanation.
- The gap must be specific. "Something happened" is weak. "This tiny bolt grounded 300 planes"
  (shown, not written) is strong.
- Galloway's framing [secondary, https://www.colinandsamir.com/resources/the-new-rules-of-youtube-from-paddy-galloway]:
  if an idea can't be packaged clickably, it isn't an idea yet. Use packaging as the *idea filter*,
  not as the last step.
- **Failure mode:** a gap the video never closes, which is clickbait.

### 2.2 Contradiction and tension
- Two things that shouldn't coexist: a luxury brand on a bankrupt storefront, a calm face over
  chaos, a rising line labelled "loss".
- Tension is the cheapest engine of attention because the viewer's brain must resolve it.
- Works best when the contradiction *is* the thesis.

### 2.3 Stakes
- Make it legible what is won or lost, and by whom: money, lives, a company, a reputation, the
  viewer's own wallet or health.
- Stakes read through scale, faces, damage, countdowns, or a single huge number.

### 2.4 Transformation (before/after)
- A split or progression: empire → ruin, $1 → $1B, healthy reef → bleached.
- Works when the *distance* between states is the story.
- **Failure mode:** generic "before/after" with no surprise in the endpoints.

### 2.5 Scale and contrast of scale
- Tiny human beside a giant object, a giant hand moving a tiny city, a coin the size of a building.
- Scale converts an abstract number into a felt one.
- It is the workhorse of business and science explainers, and easy to generate. It is also easy to
  make generic, so tie the object to the specific subject.

### 2.6 A single focal point
- One subject the eye lands on first, then at most one or two supporting elements.
- **Gestalt test:** squint or blur the image. One shape should still dominate.
- YouTube's own tip warns against "too complex" [primary, via search extract].

### 2.7 Faces and expressions, and when faceless works

**Evidence**
- vidIQ, 500 breakout thumbnails, June 2026 (https://vidiq.com/research/youtube-thumbnail-study/)
  [primary for the study]: faces in 69% of breakouts, 75% of the top 100, 80% of the top 50.
  Exaggerated expressions were rare (about 5%).
- Eden, 507,478 videos / 2,960 thumbnails
  (https://eden.so/blog/what-makes-a-good-youtube-thumbnail/) [primary for the study, via search
  extract]: breakouts and underperformers look almost identical on checklist features. A cited
  figure: faces in 84.2% of breakouts vs 82.2% of underperformers.
- **CONFLICT:** these two do not contradict each other so much as measure different things. vidIQ
  looked only at breakouts. Eden compared breakouts against underperformers and found faces barely
  discriminate.
- **Reading:** faces are *common*, not *causal*. The concept matters more than the checklist.
- **Emotion** — **CONFLICT:**
  - Kapwing (2024, https://kapwing.com/resources/the-youtube-thumbnail-faces-that-attract-the-most-views)
    found positive expressions most reliable.
  - A Best SEO Companies study relayed by YouGov
    (https://yougov.com/articles/32864-72-popular-thumbnails-youtube-feature-human-face-a) found sad
    expressions highest in average views.
  - Neither is causal.

**Our rule** [memory]
- A face helps when it **carries information**: who is at stake, how they feel about the anomaly, or
  a real recognisable person (rights permitting).
- A stock "shocked face" carries no information and reads as generic or clickbait.
- **Faceless channels succeed when** the *object, place, chart or character* is the protagonist,
  e.g. data essays, history maps, product teardowns, illustrated explainers. Their thumbnails
  substitute:
  - an "emotional object": a cracked thing, a burning thing, a thing out of place
  - a recurring illustrated character with an expression; this is still a face, and it is legal and
    original
  - a strong graphic sign
- An illustrated character's expression does the same job as a host's face and is fully original.

### 2.8 Visual metaphor and unexpected juxtaposition
- Express the thesis as one image: debt as an anchor, a monopoly as a hand holding a city, inflation
  as a melting coin.
- **Good metaphor:** *specific to this story* and instantly decodable.
- **Bad metaphor:** a stock cliché such as a generic lightbulb, chess pieces, or "money on fire" for
  any finance topic.
- Juxtaposition puts two real things together to make a third meaning, e.g. a fast-food tray in a
  bank vault.

### 2.9 The "one idea" rule
- One proposition per thumbnail. If the concept needs "and", cut one half.
- The title can carry a second facet *only* if it complements rather than competes.

### 2.10 Text or no text

**Evidence**
- vidIQ: about 72% of breakouts had overlay text, mostly **three words or fewer** [primary for the
  study].
- **CONFLICT:** vidIQ's own design blog recommends 3–5 words. A CollabPals creator-vote study found
  big-word thumbnails beat no-text 66/100 (https://www.collabpals.com/research/youtube-thumbnail-tests)
  [secondary; preference votes, not CTR].

**Rule**
- Text must **add** information the image cannot show and the title doesn't say: a number, a label
  on the anomaly, a reframing word, a date, a contradiction.
- Text that **repeats the title** wastes the most valuable pixels. Reject it.

**Good text roles**
- **Label:** a single word pointing at the anomaly.
- **Number:** "$0.03", "1,400 km".
- **Reframe:** "LEGAL?".
- **Voice:** a quoted phrase.
- **Annotation:** an arrow or circle on a chart.

**Mechanics**
- ≤3 words where possible.
- A heavy, condensed sans or a distinctive display face from the channel's identity.
- Cap height ≥12% of thumbnail height.
- Never over a busy region. Use a backing shape or shadow when needed.

### 2.11 Colour and value contrast
- **Value (light/dark) contrast matters more than hue contrast**, because thumbnails are read at
  small sizes and on varied screens. See also `knowledge/lessons/contrast-and-luminance.md`.
- **Separation:** a light subject on a dark ground, or the reverse.
- **Hue:** one accent colour reserved for the "point", such as a red mark or a yellow highlight.
- **Feed-aware:** YouTube's UI is white (light mode) or near-black (dark mode). Pure white or pure
  black edges dissolve into one of them. A mid-tone or saturated border region separates the frame
  from the feed.
- The vidIQ finding that high contrast does *not* rise with breakout score [primary for the study]
  suggests contrast is table stakes, not a differentiator.

### 2.12 Readability at small sizes
- Pass the **168x94 test**: shrink it. Can you still name the subject, read the text, and feel the
  emotion?
- Kill fine detail, thin strokes, small faces, and multiple people.

### 2.13 Negative space
- Empty space around the subject is what lets it be seen. Crowded frames read as noise.
- Negative space also signals premium and "essay" positioning.

### 2.14 Depth, layering and subject isolation
- Three planes: background (simplified, darker or desaturated, sometimes hazed), subject (sharpest,
  brightest, most saturated), and foreground or overlay (text, arrow).
- **Isolation tools:** depth of field, rim light, a value step, a subtle outline or glow, and colour
  separation (warm subject, cool ground).

### 2.15 How title and thumbnail split the job
- **Thumbnail *shows*, title *states*.** The image is the anomaly. The title names the question or
  the stakes.
  - Example shape: image of a ruined flagship store; title "How a $40B company disappeared in 18
    months".
- **Title *teases*, thumbnail *proves*.** The title makes a claim. The image shows evidence of it,
  such as a chart or document.
- **Complement, don't duplicate.** If the thumbnail text and the title contain the same words,
  one of them is wasted.
- **MrBeast guide** (leaked 2024; Tubefilter
  https://www.tubefilter.com/2024/09/17/mrbeast-internal-production-guide-leaked-key-points/;
  Simon Willison https://simonwillison.net/2024/Sep/15/how-to-succeed-in-mrbeast-production/)
  [secondary]:
  - packaging comes *first*
  - the video must deliver what the thumbnail promises
  - if the thumbnail shows a scene, that scene must be in the video
  - Our rule: every promised element must exist in the cut.
- **Title craft** [memory]:
  - ~40–60 characters, so the key words survive truncation
  - front-load the specific noun
  - one surprise word
  - no ALL CAPS sentences
  - numbers are concrete
  - avoid vague superlatives ("INSANE", "SHOCKING")

### 2.16 Channel identity vs novelty
- Identity should come from a **grammar**: a consistent type family, accent colour, lighting rule,
  illustration style, and treatment of evidence (e.g. "documents always highlighted in our yellow").
- Novelty comes from the **concept** each time.
- **Too consistent:** the same layout with a swapped noun. That reads as template and
  mass-production (Section 1.4) and causes viewer "banner blindness".
- **Too novel:** no recognition from returning viewers.
- **Target:** a returning subscriber recognises the channel from *grammar* in under a second. A new
  viewer is hooked by the *concept*.

### 2.17 What makes thumbnails feel generic, amateurish, AI-sloppy or clickbait-y

**Generic**
- stock-photo staging
- metaphor clichés (lightbulb, chess, rocket, money rain)
- a symmetric centred subject on a gradient
- "person pointing at thing"
- a stock shocked face

**Amateurish**
- too many elements
- text over busy areas
- default fonts and drop shadows
- crude cut-outs with halo fringes
- mismatched lighting between composited elements
- JPEG artefacts
- critical content under the timestamp

**AI-sloppy** (increasingly recognisable to viewers)
- waxy or over-smooth skin
- a uniform "cinematic teal/orange" glow on everything
- garbled text or signage in the background
- hands, cutlery or tools that are wrong
- impossible yet *uninteresting* architecture
- "epic" over-detail with no focal point
- symmetrical, emotionless faces
- every element equally sharp and saturated
- the same "dramatic lighting from behind" on every thumbnail
- generated imagery standing in for documentary fact

**Clickbait-y**
- arrows and red circles pointing at nothing that matters
- emotion out of proportion to the content
- a promise the video doesn't keep
- shock imagery unrelated to the thesis
- fake UI or fake news chyrons

**Why it hurts** [primary + memory]
- It attracts the wrong viewer, who leaves early. That lowers retention and watch-time share, which
  is the Test & Compare metric.
- It invites misleading-thumbnail enforcement.
- It erodes trust, so returning viewers stop clicking.
- For an AI studio specifically, sloppiness signals "mass produced", which is the inauthentic-content
  risk.

---

## 3. Genre-by-genre patterns (descriptions, not copies)

All [memory] unless marked: generalised observation of genre conventions. "Study only" channels
are pointers for human reviewers, not templates.

### 3.1 Business and finance explainers

**Audience proposition**
- "Understand the hidden mechanism behind a company, market or money decision, and feel smart (or
  protected)."

**Archetypes**
- **The product isolated on a void:** a hero object, lit like an ad, on black or a flat brand-adjacent
  colour, with one crack or anomaly.
- **The chart that breaks:** a clean line that snaps, cliffs or goes vertical, annotated with one
  number.
- **Logo in peril:** a brand mark (careful with trademarks: editorial use only, no implied
  endorsement) melting, cracked, or in a cage.
- **The impossible number:** a giant figure ("$0.01") with an object for scale.
- **Contradiction pair:** a luxury item vs a receipt, a packed store vs an empty one.
- **Founder vs empire:** a portrait (rights permitting) against a monumental asset.

**What distinguishes the best**
- The anomaly is *specific* to the company.
- Charts are real-data-shaped, not generic squiggles.
- Restraint: dark, premium palettes rather than meme energy.
- The number in the thumbnail is the one the video explains.

### 3.2 Documentary and investigative

**Audience proposition**
- "Something real was hidden, and you'll see the evidence."

**Archetypes**
- **Evidence artefact:** a redacted document, a leaked email, a security-cam still. Authentic or
  clearly reconstructed.
- **Place with one red mark:** an aerial view or map, one location circled.
- **The person behind:** a half-lit face, or a silhouette in a doorway. Real people need rights and
  fairness checks.
- **Aftermath still:** an empty room, an abandoned site, an object left behind.
- **The timeline crack:** two dates with a gap.

**What distinguishes the best**
- Authenticity. Real material, cropped hard.
- One mark of emphasis.
- Desaturated grade with a single accent.
- No sensational overlay text.
- The thumbnail feels like an *exhibit*.

**Generation caution**
- Do not fabricate photoreal "evidence" of real events. It is a misleading-thumbnail risk and erodes
  credibility.

### 3.3 History

**Audience proposition**
- "A story with stakes, characters and a twist, told so you finally get it."

**Archetypes**
- **The map with one red mark / arrow sweep:** a territory, a single movement.
- **Character at the turning point:** an illustrated or painted figure at a decisive moment.
- **Then vs now:** the same place across centuries.
- **The artefact up close:** a coin, a seal, a weapon at monumental scale.
- **The absurd detail:** an anachronism or odd fact made visual.

**What distinguishes the best**
- A painterly or illustrated identity that looks authored. Public-domain art with a strong crop.
- Readable maps with ≤3 labels.
- Emotional stakes on a face, even an illustrated one.

### 3.4 Science and educational explainers

**Audience proposition**
- "A counter-intuitive truth about the world, made visible."

**Archetypes**
- **The object at impossible scale.**
- **Cutaway / X-ray:** look inside the thing.
- **Wrong intuition shown:** an image that looks impossible ("ice that burns").
- **The experiment frozen:** the decisive moment of a demo.
- **The diagram with one surprise:** a clean schematic with one element highlighted.
- **Question-object:** an everyday object plus one word ("WHY?" is weak; "HOLLOW?" is specific).

**What distinguishes the best**
- The thumbnail *is* the phenomenon.
- Clean, bright and precise rather than dramatic.
- Credibility through accuracy.
- Hosts' faces are used when the host is the brand.

### 3.5 Illustrated and animated entertainment

**Audience proposition**
- "Fun with a smart, funny guide. Characters you like, comedy, and a story."

**Archetypes**
- **Character reaction to the premise:** a recurring character with a strong expression beside the
  subject.
- **Absurd situation tableau:** the premise drawn as a single gag.
- **Character vs giant:** the guide character dwarfed by the subject.
- **Hand-drawn label:** the joke as a scrawled annotation.

**What distinguishes the best**
- A distinctive, consistent drawing style; the constraint *is* the brand.
- Expressions that read at 120 px.
- Bold flat colour.
- The gag is legible without the title.

**Note**
- For us this is where original IP (our own characters, see `plan_consistency`) is a durable
  advantage. Never imitate another channel's character design.

### 3.6 Minimalist and essay channels

**Audience proposition**
- "A thoughtful, beautifully made argument. Premium attention."

**Archetypes**
- **Single object, vast negative space.**
- **Typographic thumbnail:** one strong word or phrase as the image, in an authored typeface.
- **Film-still aesthetic:** a cinematic frame with letterbox, muted grade and one figure.
- **Symbol abstraction:** a geometric emblem of the idea.

**What distinguishes the best**
- Taste and restraint.
- Consistency of grade.
- Intrigue through ambiguity, *but* the title anchors the meaning.

**Risk**
- Too abstract to signal the topic. It must still pass the "what's this about?" test with the
  title.

---

## 4. Taxonomy of concept archetypes (generation vocabulary)

Each archetype names a *proposition shape*, not a look. Mix the archetype with the channel's
grammar to get an original image. The machine-readable version is in
`knowledge/thumbnail_archetypes.json`.

**Asset key**
- **GEN:** generated image
- **AUTH:** authentic, rights-cleared photo or footage still
- **ISO:** isolated subject (cut-out)
- **CHART:** data graphic
- **TYPE:** typography
- **ILLUS:** illustration or character
- **MAP:** cartographic

### A01 Impossible scale
- **Proposition:** "this is bigger, or smaller, than you think".
- **Assets:** GEN/ISO object, a human or familiar reference for scale.
- **Risks:** generic "giant thing" imagery; an AI-epic look.
- **Avoid when:** the number isn't central to the thesis.

### A02 The chart that breaks
- **Proposition:** "a trend suddenly changed".
- **Assets:** CHART (real-data-shaped), one annotation, optional ISO object.
- **Risks:** fake-looking data; too many lines.
- **Avoid when:** you have no real figure, or the story isn't a turning point.

### A03 Map with one mark
- **Proposition:** "it happened *here*" / "this place matters".
- **Assets:** MAP or AUTH aerial, one red mark or arrow.
- **Risks:** illegible at small size; geography-only intrigue.
- **Avoid when:** the location is incidental.

### A04 Hero object on a void
- **Proposition:** "the whole story lives in this one thing".
- **Assets:** ISO product or object, studio lighting, flat ground.
- **Risks:** looks like an ad with no tension.
- **Avoid when:** the object has no anomaly to show. Add the crack or price tag, or pick another
  archetype.

### A05 Contradiction pair
- **Proposition:** "these two things shouldn't coexist".
- **Assets:** two ISO subjects or a split frame.
- **Risks:** split-screen cliché; the two halves compete.
- **Avoid when:** the contradiction isn't the thesis.

### A06 Before / after transformation
- **Proposition:** "look how far it fell, or rose".
- **Assets:** AUTH or GEN pair, the same framing.
- **Risks:** predictable endpoints.
- **Avoid when:** the change is small or slow.

### A07 Evidence exhibit
- **Proposition:** "here's the proof".
- **Assets:** AUTH document or still, one highlight, optional redaction.
- **Risks:** fabricated evidence (prohibited); unreadable text.
- **Avoid when:** you lack real, cleared evidence.

### A08 Face reacts to the anomaly
- **Proposition:** "a person (or character) feels this. You will too".
- **Assets:** host or AUTH person (rights) or ILLUS character, plus a subject element.
- **Risks:** stock shocked-face clickbait; likeness rights.
- **Avoid when:** the emotion would be fake or disproportionate.

### A09 The impossible number
- **Proposition:** "this figure is absurd".
- **Assets:** TYPE number plus ISO object for context.
- **Risks:** a number with no anchor; repeating the title.
- **Avoid when:** the number also appears in the title. Pick one place.

### A10 Visual metaphor
- **Proposition:** "the idea, made physical".
- **Assets:** GEN composite or ILLUS.
- **Risks:** cliché metaphors; too clever to decode.
- **Avoid when:** you can't decode it in one second without the title.

### A11 Cutaway / inside view
- **Proposition:** "see how it actually works".
- **Assets:** ILLUS or GEN cutaway, a highlighted component.
- **Risks:** detail overload.
- **Avoid when:** the mechanism isn't the payoff.

### A12 The aftermath
- **Proposition:** "something happened here. What?"
- **Assets:** AUTH or GEN empty scene, one telling object.
- **Risks:** too vague; atmospheric with no hook.
- **Avoid when:** the cause is the whole story and can't be withheld.

### A13 Silhouette / the person behind
- **Proposition:** "who did this?"
- **Assets:** ILLUS or GEN silhouette, AUTH context.
- **Risks:** true-crime cliché; implying guilt.
- **Avoid when:** the subject is a real living person where insinuation is unfair.

### A14 Then vs now (same place)
- **Proposition:** "time changed this".
- **Assets:** AUTH archive plus AUTH or GEN present, matched framing.
- **Risks:** a dull pair.
- **Avoid when:** the change isn't striking.

### A15 Typographic statement
- **Proposition:** "one word or phrase is the hook".
- **Assets:** TYPE (authored), minimal texture or object.
- **Risks:** reads as a slide; weak in browse.
- **Avoid when:** the audience is broad and casual, or the word duplicates the title.

### A16 Absurd tableau / gag
- **Proposition:** "the premise is funny".
- **Assets:** ILLUS characters and scene.
- **Risks:** the joke needs the title; off-brand tone.
- **Avoid when:** the video is serious, or the gag misrepresents the content.

### A17 Character vs giant
- **Proposition:** "our guide faces something enormous".
- **Assets:** ILLUS character plus GEN or ISO giant subject.
- **Risks:** repetition across episodes.
- **Avoid when:** used in the previous three uploads.

### A18 Countdown / ticking stakes
- **Proposition:** "time is running out".
- **Assets:** TYPE clock or date, ISO subject.
- **Risks:** false urgency, which is clickbait.
- **Avoid when:** there is no real deadline.

### A19 Ranking / tier glimpse
- **Proposition:** "where does X rank?"
- **Assets:** a partial ISO lineup, one obscured or highlighted.
- **Risks:** list-video cheapness.
- **Avoid when:** the video isn't comparative.

### A20 Cinematic still
- **Proposition:** "a story worth your evening".
- **Assets:** GEN or AUTH frame, letterbox, grade, one figure.
- **Risks:** pretty but vague; AI-glossy.
- **Avoid when:** the topic isn't legible without strong title support.

---

## 5. Critic rubric

### 5.1 Concept-level rubric (before rendering)

Score each concept 0–2 per criterion. **Hard fails** (marked ✗) reject the concept outright.

1. **Thesis fidelity ✗.** Does the concept express *this video's* thesis, not the topic in general?
   Could it be the thumbnail for a competitor's video on the same topic? If yes, score 0.
2. **Truthfulness ✗.** Is every promised element in the cut? Is nothing fabricated as real
   evidence? Is the emotion proportional to the content?
3. **Proposition clarity.** Can the critic write the viewer's reason to click in ≤12 words?
4. **Single idea.** One focal subject, one proposition, no "and".
5. **Curiosity / tension / stakes.** At least one present and specific.
6. **Title complementarity.** Do the title and thumbnail split the job, with no word overlap
   between thumbnail text and title?
7. **Audience fit.** Does it attract the viewer the video will satisfy (qualified click)?
8. **Originality.** Does it avoid listed clichés (2.17)? Does it differ from the channel's last 5
   packages in archetype or composition?
9. **Feasibility ✗.** Can the required assets be produced to quality, with rights cleared and a
   rights-ledger entry? Avoid photoreal faces of real people, and avoid generated text unless it
   will be set in type.
10. **Channel grammar.** Does it fit the identity grammar (type, accent, lighting rule) without
    being a template clone?
11. **Small-size potential.** At 168x94, is the idea still carried by one shape?

**Pass threshold:** no ✗ and a total ≥15/22.

### 5.2 Execution-level rubric (after rendering)

**Technical QC** (automatable)
- 1280x720, 16:9.
- ≤2 MB.
- sRGB.
- No content in the bottom-right timestamp zone or the bottom 6%.
- Text cap height ≥12% of height.
- Text contrast ratio ≥4.5:1 against its local background.
- Global luminance range is wide (histogram not compressed).
- The saliency peak falls on the intended subject.
- No garbled generated text.
- Test on both light and dark feed backgrounds.

**Critic checks**
1. **Squint/blur test.** One dominant shape.
2. **168x94 test.** Subject, text and emotion are readable.
3. **Focal accuracy.** The eye lands on the anomaly first, then the text.
4. **Composite integrity.** Consistent light direction, matched grain/noise, no halo fringes, edges
   believable or deliberately stylised.
5. **AI-slop scan.** Hands, faces, text, anatomy, uniform glow, over-detail, plastic skin.
6. **Grade.** Subject separated by value; accent colour reserved for the point.
7. **Feed test.** Place it in a mock grid of 12 neutral placeholder tiles (abstract blocks, not
   scraped thumbnails). Does it stand out and still look like *our* channel?
8. **Title pairing read.** Read the title and thumbnail together. Is the click reason obvious and
   honest?

### 5.3 Grounds to reject all candidates and propose a new direction

Reject the whole slate and return to concepting if any of these holds:
- All candidates share one proposition, even if the visuals differ.
- None passes the thesis-fidelity test; they are all "topic thumbnails".
- None survives the 168x94 test.
- The only high-scoring concepts depend on fabricated evidence or exaggerated emotion.
- All candidates use the channel's last-used archetype (staleness).
- The editorial thesis itself can't be packaged. Escalate to the director: per Galloway's filter,
  the idea or angle may need reworking, not the thumbnail.

**When proposing a new direction**
- State which *proposition* was missing ("none of these show stakes for the viewer").
- Propose 2–3 new archetypes from the taxonomy that would supply it.

### 5.4 Making the three test candidates genuinely different

Test & Compare rewards *diversity*: tests resolve faster with distinct variants, and only distinct
variants teach us something.

**Rules**
- **Different propositions.** Each candidate answers a different "why click?". For example:
  - (A) mechanism curiosity: cutaway or chart
  - (B) human stakes: face or aftermath
  - (C) scale or absurdity: impossible scale or number
- **Different archetypes,** and preferably different asset types (authentic vs generated vs
  typographic).
- **Different title angles** when testing combinations: question vs statement vs number-led. Each
  title is paired with the thumbnail it complements.
- **Not allowed as a "difference":** colour swaps, text colour, crop nudges, swapping the arrow,
  adding or removing a glow. Those belong in a later refinement test, if ever.
- **Distinctness check:**
  - The critic writes each candidate's proposition in ≤12 words. Any two that paraphrase each other
    fail.
  - Optionally compute CLIP or embedding similarity between renders, and reject pairs above a
    threshold (e.g. cosine > 0.9; calibrate on our own data).
- **Upload order:** upload the critic's favourite first, so it is the default if the result is
  inconclusive.

---

## 6. Tools and resources

### 6.1 Analysis and testing tools

Verify current features and pricing before any purchase. Per `restrictions.md`, no purchases
without owner approval.

**YouTube Test & Compare** [primary]
- Free.
- Watch-time-share metric.
- Up to 3 variants.
- No public API for creating tests, as far as known [memory].

**TubeBuddy** [secondary]
- Runs third-party A/B tests by rotating thumbnails or titles.
- Lets you choose CTR, watch time or other metrics.
- Declares a winner at 95% significance.
- Variant count reported as 2–3. **CONFLICT** between sources.
- Has a Thumbnail Analyzer/creator.
- Sources: https://www.tubebuddy.com/tools/youtube-thumbnail-test;
  https://www.tubebuddy.com/blog/a-b-testing-youtube-ctr/.
- Pricing conflicts across sources.

**vidIQ** [primary for research pages]
- Outlier/breakout data.
- AI thumbnail and title tools.
- Published studies (thumbnail study, title formulas:
  https://vidiq.com/research/youtube-title-formulas-study/).

**1of10** [secondary, from a competitor's review; treat with caution]
- Outlier-video database used for packaging research.
- Includes AI thumbnail/title generators on higher tiers.
- A free tier exists.
- API availability unconfirmed. One review says no API.
- Source: https://outlierkit.com/resources/1of10-review/.

**ThumbnailTest.com** [memory]
- Third-party automated A/B/C testing by rotating thumbnails or titles via the YouTube API.
- Reports CTR and watch time.
- Not verified this session.

**Spotter Studio** [memory]
- Creator ideation suite: brainstorm, title and thumbnail concepting, outlier research.
- Not verified this session.

**Eden** [secondary]
- Analytics; published the 507k-video study.

**CreatorML** [secondary]
- Commercial CTR-optimisation predictor (https://www.futuretools.io/tools/creatorml).

**Use for us**
- Outlier databases are useful for *proposition* research: which angles an audience responds to in
  a niche.
- The rubric forbids copying the visuals. Log the *proposition pattern* only.

### 6.2 Open-source code, datasets and models

**Thumbnail datasets**
- **Yahoo Hecate**: thumbnail selection and video summarisation code, https://github.com/yahoo/hecate.
  Its dataset of 1,118 videos with editor-chosen thumbnails is at https://github.com/yalesong/thumbnail
  [secondary via search].
- **CHECKER**: clickbait-thumbnail detection, https://github.com/XPandora/CHECKER. 8,987 videos, 787
  crowd-labelled [secondary via search]. Useful for a *clickbait-risk* classifier in our critic.
- **Hugging Face thumbnail datasets** (licences and contents unverified; check before use):
  - https://huggingface.co/datasets/vargr/yt_thumbnail_dataset
  - https://huggingface.co/datasets/SarimOne/youtube-thumbnails
  - https://huggingface.co/datasets/epinfomax/youtube-thumbnail-analysis
  - "Trending YouTube Video Thumbnails" (Zhang, Aktas, Luo 2024),
    https://service.tib.eu/ldmservice/dataset/trending-youtube-video-thumbnails
  - These were scraped from YouTube; check terms before any training use.

**Saliency (for focal-point QC)** [memory]
- DeepGaze IIE: https://github.com/matthias-k/DeepGaze. Licence: check.
- TranSalNet.
- UMSI (graphic-design saliency, Fosco et al., 2020; better than natural-image saliency for
  designed images).
- NTIRE 2026 video saliency challenge data: https://github.com/msu-video-group/NTIRE26_Saliency_Prediction
  [secondary via search].
- Use saliency to verify that the attention peak sits on the intended subject.

**Aesthetic / quality scoring** [memory]
- LAION aesthetic predictor (CLIP-based).
- NIMA.
- Q-Align / Q-Future family for IQA.
- These are weak proxies, useful only as sanity filters.

**Segmentation for cut-outs** [memory]
- SAM 2 / SAM family.
- BiRefNet; RMBG (BRIA, licence restrictions apply).
- rembg as a wrapper.

**Text detection for QC** (catches garbled generated text) [memory]
- PaddleOCR; EasyOCR.

**Hugging Face Space "Youtube_Thumbnail_CTR_Analyzer"**
- Showed a runtime error [secondary via search]. Hobby-grade; not a dependency.

### 6.3 Academic and industry work on thumbnails and CTR

- **Google Research (2015).** "Improving YouTube video thumbnails with deep neural nets" (auto-frame
  selection by a quality model),
  https://research.google/blog/improving-youtube-video-thumbnails-with-deep-neural-nets/ [primary].
- **Yu & Shi.** "A Multi-modal Deep Learning Model for Video Thumbnail Selection",
  arXiv:2101.00073 [primary]. Uses frames, title, description and audio; frames *selection*, not
  CTR.
- **SocialML** (arXiv:1802.02204). ResNet50 popular/unpopular thumbnail classification on about 37k
  Facebook videos, 66% accuracy [primary]. Shows how weak image-only prediction is.
- **BaitRadar** (arXiv:2505.17448). Multimodal clickbait detection including thumbnails [primary].
- **GIF Thumbnails: Attract More Clicks to Your Videos** (AAAI 2021),
  https://ojs.aaai.org/index.php/AAAI/article/view/16416 [primary].
- **Clickbait thumbnail work (CHECKER)**, Penn State ECML-PKDD 2021,
  https://pike.psu.edu/publications/ecmlpkdd21.pdf [primary].
- **Industry correlational studies:**
  - vidIQ 2026
  - Eden (507k videos)
  - Kapwing 2024 emotion study
  - YouGov / Best SEO Companies
- **Takeaway:**
  - Image-only CTR prediction is weak, and published accuracies are modest.
  - Large correlational studies find thumbnail *features* barely separate breakouts from
  underperformers (Eden).
  - The *concept and topic* dominate.
  - So invest in concept generation and critique, and treat any CTR predictor as a tie-breaker at
    most.

### 6.4 Professional design techniques (craft vocabulary for render plans) [memory]

**Subject cut-out**
- High-quality matte (SAM/BiRefNet), then refine hair or edges.
- Add a 1–3 px edge choke to avoid fringing.
- Optional **stroke** (white or accent, 4–10 px at 1280 width) or **outer glow** for separation.
- Use strokes sparingly. Heavy white strokes read as "YouTube-generic". Prefer separation by
  light and value.

**Rim light**
- A bright edge on the side opposite the key light, coloured to match the background accent.
- Sells the composite and separates the subject from a dark ground.
- Generate it with the subject, or paint it as a dodge layer along the edge.

**Light matching**
- One key-light direction across all elements.
- Contact shadows under objects.
- Match colour temperature, then apply a unifying grade on top.

**Depth haze / atmospheric perspective**
- Lighten and desaturate the background toward the haze colour.
- Add slight blur to the background (lens depth of field).
- Optional volumetric light shafts, used rarely.

**Colour grading**
- Global grade for mood (e.g. cool shadows, warm highlights).
- Subject locally +exposure, +saturation, +clarity.
- Background −saturation.
- Reserve the accent hue for the point.
- Vignette subtly to steer the eye.

**Value structure**
- Plan in three values first (dark / mid / light) as a thumbnail sketch.
- The subject takes the extreme value against its neighbours.

**Type treatments**
- Heavy condensed sans or the channel's display face.
- Tight tracking, all caps or sentence case per identity.
- Legibility devices:
  - a solid shape behind the text, or a hard drop shadow (offset, no blur)
  - an outline sized relative to the cap height
  - a gradient scrim
- Highlight one word in the accent colour.
- Never put generated-image text in the final render. Set all text in real type in the compositing
  stage.

**Annotation**
- Hand-drawn circles or arrows only when pointing at the *anomaly*.
- Match the channel's highlighter grammar.

**Sharpening and export**
- Downscale from the master with a quality resampler.
- Output-sharpen lightly at the final size.
- Check for JPEG banding in gradients; add a little noise to prevent it.

**Grain unification**
- Add uniform film grain over the composite so generated, photo and type layers share texture.
  This is one of the strongest anti-"AI-sloppy" moves.

---

## 7. Operational recipe for the agent pipeline

Decision point: `packaging`, with `critic` for the reviews. Steps:

### Step 1. Thesis intake
- **From** the editorial brief, take:
  - the one-sentence thesis
  - the *payoff* (what the viewer knows or feels at the end)
  - 3–5 *visual facts* that exist in the cut (shots, documents, charts, characters)
  - the rights status of each fact
- **Output:** `packaging_brief`.

### Step 2. Audience proposition
- Write 3–5 candidate *reasons to click*, each ≤12 words, each a different lever:
  - mechanism curiosity
  - stakes for the viewer
  - contradiction
  - scale
  - human story
  - humour
- Mark which ones the video *fully pays off*. Only those survive.

### Step 3. Concept generation (6–10 concepts)
- For each surviving proposition, pick 2–3 archetypes from `thumbnail_archetypes.json` that suit
  the genre and are not used in the channel's last 3 uploads.
- Each concept specifies:
  - proposition
  - archetype id
  - one-sentence image description (subject, anomaly, ground)
  - focal point
  - text role (none / label / number / reframe), with ≤3 words
  - asset plan (GEN / AUTH / ISO / CHART / TYPE / ILLUS / MAP, plus rights source)
  - risk notes
- Require at least 3 distinct archetype families and at least 1 non-generated asset route (authentic
  or typographic/chart) in the slate.

### Step 4. Title pairing
- For each concept, write 2–3 titles that **complement** it:
  - the title states what the image shows
  - or the title teases and the image proves
- 40–60 characters, specific noun front-loaded.
- Enforce no shared words between thumbnail text and title.
- Tag each with its angle: question / statement / number / story.

### Step 5. Concept critic → shortlist of 3
- Apply the 5.1 rubric.
- Choose the top concept for each of **three different propositions** (5.4).
- If fewer than 3 pass, or the 5.3 triggers fire, run the **reject-all loop**:
  - state the missing proposition
  - regenerate with the suggested archetypes (max 2 loops)
  - then escalate to the director with "packaging risk: angle may be weak".

### Step 6. Asset and compositing plan
For each of the 3, produce a layer plan:
- background
- subject (source, cut-out method)
- lighting rule
- grade
- type spec
- annotation
- the rights-ledger entries needed

Rules:
- Generated layers get prompts that describe *one subject, one light, simple ground, no text*.
- All text is set in type later.
- For documentary or real events, authentic assets come first.

### Step 7. Render
- Generate or collect the layers.
- Composite at 3840x2160 (or 2560x1440).
- Apply the technique stack (6.4).
- Export 1280x720 at ≤2 MB.

### Step 8. Technical QC (automated)
- Run the 5.2 checks:
  - specs
  - safe zones
  - OCR for garbled text
  - text contrast
  - saliency peak on subject
  - small-size renders at 168x94 and 320x180
  - light/dark feed mock
- Fail → return to step 7 with a specific fix.

### Step 9. Execution critic
- Apply the 5.2 critic checks on the small and large renders, paired with their titles.
- Run the distinctness check across the 3.
- Fail options:
  - fix and re-render (max 2)
  - or swap in the next shortlisted concept
  - or reject all and return to step 3 with notes

### Step 10. Hand-off
- Package the 3 thumbnail+title pairs, with the critic's favourite marked as upload #1.
- Include the test hypothesis: "A (mechanism) vs B (stakes) vs C (scale)".
- Publishing is an owner action; see `restrictions.md`.

### Step 11. Learning loop (post-publish, owner-supplied data)
- Record:
  - the Test & Compare result state and watch-time-share split
  - CTR by traffic source
  - first-30-second retention
- Update `knowledge/lessons/` entries with *proposition-level* lessons, e.g. "stakes beat
  mechanism for the finance audience 3 of 4 times". Never record "red beat blue".

---

## Appendix A. Quick reject list for critics
- Thumbnail text repeats title words.
- More than one focal subject.
- A shocked stock face with no informational role.
- Arrows or circles pointing at nothing important.
- Generated photoreal "evidence" of real events or people.
- Garbled generated text anywhere.
- Content under the timestamp zone.
- Unreadable at 168x94.
- Same archetype and layout as the previous upload with a swapped noun.
- Emotion or claims the video doesn't deliver.

## Appendix B. Source list
- YouTube A/B testing: https://support.google.com/youtube/answer/16391400 ;
  https://support.google.com/youtube/answer/13861714
- Thumbnail & title tips: https://support.google.com/youtube/answer/12340300
- Custom thumbnails: https://support.google.com/youtube/answer/72431
- Thumbnails policy: https://support.google.com/youtube/answer/9229980
- Spam/deceptive: https://support.google.com/youtube/answer/2801973
- CTR FAQ: https://support.google.com/youtube/answer/7628154 ;
  https://support.google.com/youtube/answer/16767369
- AI disclosure: https://support.google.com/youtube/answer/14328491 ;
  https://blog.youtube/news-and-events/improving-ai-labels-viewers-creators/
- Inspiration tab: https://support.google.com/youtube/answer/15575509
- Clickbait enforcement: https://blog.google/intl/en-in/products/platforms/strengthening-enforcement-against-egregious-clickbait-on-youtube/
- Inauthentic content: https://techcrunch.com/2026/07/20/youtube-clarifies-policies-around-ai-slop-and-upsetting-videos/ ;
  https://www.tubefilter.com/2026-07-13/youtube-inauthentic-content-monetization-policy-update/ ;
  https://techcrunch.com/2025/07/09/youtube-prepares-crackdown-on-mass-produced-and-repetitive-videos-as-concern-over-ai-slop-grows
- YouTube blog on thumbnails (2011): https://blog.youtube/news-and-events/thumbnails-your-videos-billboard-on/
- Test & Compare coverage: https://techcrunch.com/2024/06/12/youtube-creators-can-test-multiple-video-thumbnails ;
  https://vidiq.com/blog/post/youtube-launches-new-title-testing-tool ;
  https://ppc.land/youtube-expands-a-b-testing-to-include-titles-alongside-thumbnails/ ;
  https://descript.com/blog/article/how-to-ab-test-on-youtube-for-better-video-performance ;
  https://www.toptal.com/creator/post/youtube-thumbnail-ab-testing
- Creator Insider CTR: https://www.socialmediatoday.com/news/youtube-explains-some-common-algorithm-and-video-distribution-queries/581002/
- Studies: https://vidiq.com/research/youtube-thumbnail-study/ ;
  https://eden.so/blog/what-makes-a-good-youtube-thumbnail/ ;
  https://kapwing.com/resources/the-youtube-thumbnail-faces-that-attract-the-most-views ;
  https://yougov.com/articles/32864-72-popular-thumbnails-youtube-feature-human-face-a ;
  https://www.collabpals.com/research/youtube-thumbnail-tests
- Strategy: https://www.colinandsamir.com/resources/the-new-rules-of-youtube-from-paddy-galloway ;
  https://www.tubefilter.com/2024/09/17/mrbeast-internal-production-guide-leaked-key-points/ ;
  https://simonwillison.net/2024/Sep/15/how-to-succeed-in-mrbeast-production/
- Tools: https://www.tubebuddy.com/tools/youtube-thumbnail-test ;
  https://outlierkit.com/resources/1of10-review/ ;
  https://www.futuretools.io/tools/creatorml
- Academic and code:
  - arXiv 2101.00073, 1802.02204, 2505.17448
  - https://research.google/blog/improving-youtube-video-thumbnails-with-deep-neural-nets/
  - https://ojs.aaai.org/index.php/AAAI/article/view/16416
  - https://pike.psu.edu/publications/ecmlpkdd21.pdf
  - https://github.com/yahoo/hecate ; https://github.com/yalesong/thumbnail ;
    https://github.com/XPandora/CHECKER
  - https://github.com/msu-video-group/NTIRE26_Saliency_Prediction
  - https://github.com/matthias-k/DeepGaze
