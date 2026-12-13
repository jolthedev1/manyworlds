# Thumbnail craft: from packaging rules to single-image ideas

**Date.** 2026-12-13.

**Purpose.** This document extends `docs/research/THUMBNAIL_INTELLIGENCE.md`. It does not repeat it.
That document covers the rules: YouTube specs, policy, archetypes A01–A20, the concept rubric and
technical QC. This one covers the **creative discipline** the owner says is missing. It asks how an
art director turns a proposition into *one surprising picture*, and how to make that picture with an
image model and finish it ourselves.

**The owner's complaint, restated as a diagnosis** [inference, from reading our code]
- "Financial presentation slides". The `typographic` and `chart` routes in
  `studio/thumbnail_render.py` render a word or a line on a flat ground. That is the *form* of a
  slide. Without a picture-idea, a chart is a chart, not a thumbnail.
- "Dark or generic imagery". `generated_prompt()` passes the concept's literal `visual` sentence
  plus "strong single light source, calm negative space". That asks for a well-lit *scene*. It does
  not ask for an *idea*. Image models answer literal prompts with the statistical average picture,
  which reads as stock: dark, moody, centred, generic.
- **The missing step** sits between "proposition" and "render". A human art director spends most of
  their time there: **finding the image** (metaphor, juxtaposition, the wrong detail). Section 1
  turns that step into questions and "moves" that an agent can run. Section 7 says where it goes in
  the pipeline.

## Evidence labels and access notes

- **[primary]**: the organisation's own page, model card, licence text or API response.
- **[secondary]**: trade press, analytics vendors, interview summaries, freelancer listings.
- **[practitioner opinion]**: what a named designer, art director, editor or strategist says works.
- **[inference]**: my reasoning or craft knowledge from training (to mid-2026), **not re-verified this
  session**. Treat it as a hypothesis to test.
- **Access.** WebFetch was blocked for every non-allowlisted host tried: blog.youtube, gizmodo.com,
  magculture.com, skills.sh. The GitHub API is not enabled for this session. Claims from those sites
  come from **web-search extracts** and are marked "(search extract)". The OpenRouter API
  (`openrouter.ai/api/v1/images/models` and `/endpoints`) *was* reachable. The model and pricing data
  in Section 5 is **[primary, API response, 2026-12-13]**.
- **No images were viewed.** No YouTube or platform images were downloaded or looked at. Every
  channel description in Section 4 comes from text sources or from memory. Each is flagged.

---

## 1. Craft principles that survive 168–360 px

### 1.1 How single-image ideas are made in editorial and advertising

**Editorial covers: concept first, execution second**
- **The Economist.** An in-house designer owns the *concept*. The illustrator "just draws the
  pictures" [practitioner opinion, cartoonist quoted via search extract:
  https://davidparkins.com/Economist_covers.html]. Cover subjects are shortlisted and then reviewed
  by senior editors with the designers [secondary, search extract:
  https://medium.com/the-nib/the-front-page-2f33ab69b59a].
  - People who have worked on these covers say the job is "finding the metaphor, the pun, the image
    that suddenly makes the story snap into focus" [practitioner opinion, LinkedIn post, search
    extract; weigh lightly].
  - A famous example used a piece of toast to carry a pun ("cheap food is toast")
    [secondary: https://content.time.com/time/specials/2007/article/0,28804,1686204_1686303_1692258,00.html].
  - **Lesson.** The image *is* a sentence. The pun or metaphor makes the argument, and execution
    serves it.
- **The New Yorker (Françoise Mouly).** She calls the cover "the one image that needs the most
  nursing". She tries never to let covers settle into a familiar look "except in its approach"
  [practitioner opinion: https://www.itsnicethat.com/features/francoise-mouly, search extract].
  - She asks of an image: beautiful is fine, "but what does the image say?" The aim is "the one
    that will provoke discourse"
    [practitioner opinion: https://www.npr.org/2012/05/01/151688634/blown-covers-not-ready-for-the-newsstand;
    https://guernicamag.com/?p=70459, search extracts].
  - She keeps a stack of rejected covers (*Blown Covers*). Rejection is part of the craft.
  - **Lesson for us.** Consistency should live in the *approach*, not the look. This matches the
    "grammar, not template" rule in THUMBNAIL_INTELLIGENCE §2.16.
- **Bloomberg Businessweek (Richard Turley, 2010–14).** He hoped for "a bit of naughtiness and
  cheekiness": "I like work that just feels a bit wrong"
  [practitioner opinion: https://www.itsnicethat.com/features/richard-turley-in-conversation-graphic-design-290719,
  search extract]. The team "made a few good covers in the first year, then gained confidence"
  [secondary: https://032c.com/magazine/richard-turley-a-lazy-modernist-in-corporate-america].
  - **Lesson.** Business subjects do not have to look like business. Irreverence, literalised idioms
    and deliberate wrongness are what made a finance magazine's covers memorable.
  - **Our gap.** "Financial slides" is the safe, serious register this approach rejected.
- **Christoph Niemann (New Yorker, NYT illustrator).**
  - His *Sunday Sketching* exercise takes a real object, such as a shoe, bananas or a paperclip, and
    draws around it until it becomes something else. In one, a wedding shoe became a shark recalling
    the *Jaws* poster. He names the hard part as "freeing himself from the object's actual function"
    [secondary: https://www.npr.org/2016/10/31/499807738/how-does-christoph-niemann-make-art-look-effortless-with-a-lot-of-work].
  - He starts "with a punch line and works backwards". Ideas come from "endless nonsensical
    iterations", and ideas that arrive fully formed in his head "are usually reiterations of past
    work" [practitioner opinion: https://www.designboom.com/art/christoph-niemann-interview/;
    https://www.thisiscolossal.com/2023/03/interview-christoph-niemann/, search extracts].
  - **Lesson for an LLM.** The first idea is the cliché (Niemann's "reiteration"). Generate many,
    discard the first few, and start from the punchline: what the viewer should *feel* or *get*.
- **Noma Bar.** He works with flat colour, minimal detail and **negative space that carries a second
  image**. The aim is "surprise, double meaning and the unexpected"
  [practitioner opinion: https://www.dutchuncle.co.uk/blog/noma-bar-say-more-with-less-james-sommerville;
  https://en.wikipedia.org/wiki/Noma_Bar, search extracts].
  - **Lesson.** Two readings in one silhouette is the densest idea a small image can hold. It is
    also very legible at small sizes, because it is flat and high-contrast.

**Advertising: one proposition, one image**
- **David Abbott / AMV for The Economist.** White type out of red. Eight words and a number ("'I
  never read The Economist.' Management trainee. Aged 42.") imply a whole reader identity
  [secondary: https://marketingarchive.beehiiv.com/p/david-abbott-britains-finest-copywriter;
  https://www.npr.org/2014/05/31/317437696/david-abbott-the-one-liner-king-of-advertising].
  - **Lesson.** A *type-only* piece works when the line contains a twist the reader completes. A
    typographic thumbnail without a twist is a slide. The fault is the missing idea, not the route.
- **Visual rhetoric research (Phillips & McQuarrie 2004, "Beyond Visual Metaphor", *Marketing
  Theory* 4:113–36)** [primary citation; content partly from training, inference].
  - The paper classifies ad images on two axes:
    - **Visual structure.** *Juxtaposition*: two things side by side. *Fusion*: two things merged into
      one object. *Replacement*: one thing shown in place of another the viewer expects.
    - **Meaning operation.** *Connection*, *comparison for similarity*, and *comparison for opposition*.
  - The structures are ordered by **complexity**: replacement is hardest to decode, then fusion,
    then juxtaposition. Richer figures are more rewarding *when decoded*, but they carry a higher risk
    of failing to communicate [inference: summary of the typology; the nine-cell names could not be
    verified this session].
  - **Operational use.** At thumbnail size and in a 1-second glance, prefer **fusion** (the "X made of
    Y" object) and **juxtaposition**. Use **replacement** only when the expected object is extremely
    familiar, such as a dollar bill, a globe or a padlock.

### 1.2 Questions the art-director agent must answer before any prompt

Answer these in order. Each answer is a short string stored on the concept.

1. **Punchline.** What should the viewer *get or feel* in one second? Write it as a feeling plus a
   fact, e.g. "unease: the safe asset is the fragile one".
2. **Protagonist.** What single *thing* carries the story? Name an object, place, person-type or
   number, not a topic. "Banking" is a topic; "a bank vault door" is a thing.
3. **The familiar.** Which recognisable object or icon will the viewer decode *instantly*? Ideas
   built on unfamiliar objects fail at 168 px.
4. **The violation.** What is *wrong* with it? Use one of the moves in §1.3. Without a violation the
   picture is stock.
5. **Why only this video?** Could this image sit on a competitor's video on the same topic? If yes,
   tie the violation to this story's specific fact (company, number, era, mechanism).
6. **Decode test.** Can a stranger say what it is in five words *without the title*? If not, simplify
   the image. Do not explain it in text.
7. **Division of labour.** What does the title add that the image cannot? What does the image prove
   that the title only claims? (See §1.5.)
8. **Value plan.** Where is the darkest dark and the lightest light? The focal object should sit at
   one extreme of value against its neighbours.
9. **Register.** Which visual register suits the audience: photographic, editorial illustration,
   clean 3D object, painterly, crude or comic? (Genre guidance in §2.)
10. **Promise check.** Is the violation *in the video*, as a scene, fact or argument? If not, discard
    it.

### 1.3 Generative moves: the image-idea vocabulary

Each move transforms a **familiar object** into an **idea**. "Works when" and "fails when" are
[inference] from editorial and advertising practice. A concept should name its move, the way it
already names its archetype.

| # | Move | Recipe | Works when | Fails when | Example shape (illustrative, not a real thumbnail) |
|---|---|---|---|---|---|
| M1 | **Object substitution (replacement)** | Put object B where object A is expected | A's slot is iconic (the lightbulb in a lamp, the ball in a net) and B *is* the thesis | A's context is not instantly recognisable | A shipping container where the battery should be in a phone outline: logistics is the product |
| M2 | **X made of Y (material swap / fusion)** | Build the protagonist from the material of its cause or consequence | The material reads at small size: ice, sand, paper money, rust, glass, LEGO-like bricks | The material needs close inspection; texture vanishes at 168 px | A skyscraper made of stacked credit cards, one card bent |
| M3 | **Scale violation** | Something tiny made monumental, or vice versa, with one reference | The magnitude *is* the thesis and the reference is universal (hand, person, coin) | It is "giant thing" spectacle without the story fact (THUMBNAIL_INTELLIGENCE A01 risk) | A grain of rice the size of a truck on a weighbridge |
| M4 | **The single wrong detail** | A perfectly ordinary, ad-lit object with one anomaly | Premium, restrained brands; investigative or business stories | The anomaly is too small to see; it needs a crop or zoom | A pristine luxury watch whose second hand is a fuse |
| M5 | **The impossible object** | An object that cannot exist but reads instantly | The impossibility *is* the contradiction in the thesis | It merely looks surreal ("AI weird") with no argument | A padlock with a keyhole on both sides labelled by two companies |
| M6 | **Before/after in one object** | One object half in state A, half in state B, seam visible | The transformation is the story; the seam is the drama | Both halves are equally busy; the eye cannot find the seam | A factory half-new and half-ruined, split by a sharp diagonal |
| M7 | **Intimate close-up of an abstract thing** | Make a statistic, system or idea into a tactile macro object | Abstract subjects: inflation, interest rates, an algorithm, a law | The object chosen is a cliché (coins, chess, lightbulb) | "The Fed rate" as a single brass dial on a vault, needle in the red |
| M8 | **Map or diagram as object** | A chart or map becomes physical: a cliff, a road, a crack, a rope | Turning-point stories; replaces the slide-like chart | The chart is still drawn as a chart, which is the slide failure | A revenue line extruded into a mountain ridge; a tiny hiker at the cliff edge |
| M9 | **Juxtaposition pair** | Two recognisable objects, side by side, that should not meet | Contradiction is the thesis; both objects are iconic | The pair needs a caption to explain the link | A fast-food tray on a bank-vault shelf |
| M10 | **Literalised idiom** | Draw the figure of speech literally (Turley's "feels a bit wrong") | English-speaking audience; the idiom matches the thesis | The idiom is culture-specific or cheesy ("money down the drain") | "Too big to fail" as a giant bank resting on a single toothpick |
| M11 | **Negative-space double read** | A silhouette containing a second image (Noma Bar) | Flat illustration register; two strongly iconic shapes | Either shape is weak; the trick reads only large | A factory chimney whose smoke silhouette is a falling chart |
| M12 | **Evidence as object** | A real artefact (document, receipt, ticket) staged as a hero product | Investigative or historical stories with *real* artefacts | The artefact is fabricated (policy and trust risk, see THUMBNAIL_INTELLIGENCE §1.4) | A real, rights-cleared annual-report page, one line highlighted, shot like jewellery |
| M13 | **Character in the idea** | Our recurring original character *inside* the metaphor | Illustrated properties; gives faceless channels a face | The character is decoration, not acting on the anomaly | Our character trying to hold shut a vault door with data spilling out |
| M14 | **Frozen moment** | The instant before or after the decisive event | Stakes and tension; science and history | The moment is ambiguous or needs motion to read | A domino mid-fall, labelled only by its shape |

**Move-selection rules** [inference]
- Each slate of 8 concepts uses at least 5 *different moves*. Today only archetypes are diversified.
- Moves M2, M3, M4, M8 and M9 are the most robust at 168 px. Prefer them for broad-audience
  videos.
- M5, M10 and M11 have the highest ceiling and the highest decode risk. The critic should run the
  five-word decode test (§1.2 Q6) on them first.
- **Ban list for M7 and M1:** the generic lightbulb, chess pieces, rocket, money rain, the dollar
  bill on fire, a puppet on strings, an iceberg (unless the video *is* an iceberg format), a brain
  with gears, a handshake, hooded hackers. Add to the list from our own critic logs.

### 1.4 Visual mechanics at thumbnail size

These extend THUMBNAIL_INTELLIGENCE §2.6–2.14 with craft detail [inference unless marked].

- **Silhouette first.** An idea that survives as a flat black shape on white survives at 168 px.
  - Test it: threshold the render at 50% luminance after a downscale to 168×94. The protagonist must
    still be a recognisable shape.
  - This is the cover-designer's "thumbnail sketch" practice, applied literally.
- **Figure–ground.** The protagonist should touch neither the frame edge nor another busy shape.
  - Leave a "moat" of calm ground of at least ~4% of frame width around it.
  - In composites the moat is often lost to background detail. Generate the background
    *separately* and simpler (see §5.3).
- **Focal hierarchy: 1 + 1 + 0.**
  - One protagonist, at about 30–60% of frame area.
  - One secondary element: text, *or* a scale reference, *or* a character. Not all three.
  - Zero decorative elements. Every additional element halves the time spent on the main one.
- **Scale contrast is relative.** A "giant" object needs a reference at ≤10% of its size. Two
  similar-sized objects read as a pair, not as scale.
- **Colour contrast, ad-style.** Pick a *complementary pair*: one hue for the protagonist, its
  opposite for the ground. Then reserve a third accent for the anomaly.
  - Desaturate everything else.
  - Our dark-ground default tends to produce low-key images, which read as "dark and generic". Try
    mid-key and high-key grounds too: saturated flat colour, warm paper, sky. Low contrast in a
    high-contrast feed can itself stand out [practitioner opinion, cited in
    https://buffer.com/library/youtube-thumbnails/, search extract].
- **Lighting as meaning.** Ad lighting (soft key, crisp rim, clean shadow) signals "product, value,
  desire". Hard top light signals "interrogation, evidence". Low-key signals "mystery, threat".
  - Choose the lighting from the punchline. Do not default to "dramatic".
- **Texture budget.** At 168 px, texture is either noise or a material cue. Allow one material cue
  (rust, ice, paper) and render everything else smooth.
- **Cropping for intimacy.** Cropping into the object (macro, part of the object outside the frame)
  makes it bigger and more urgent than showing it whole. Editorial photographers crop harder than
  our prompts ask for.

### 1.5 Text, image and title: who does which job

These extend THUMBNAIL_INTELLIGENCE §2.10 and §2.15 [inference, consistent with the sources there].

- **Image = the anomaly. Title = the frame. Thumbnail text = the twist only the image's owner could
  add.** If the image plus title are self-sufficient, set *no* text. Many of the strongest editorial
  covers carry only the masthead.
- **Three legitimate jobs for thumbnail text:**
  1. **Name the anomaly** ("RECALLED"), when the image alone is ambiguous.
  2. **Anchor scale** ("$4.2B"), when the image shows scale without units.
  3. **Speak the voice** (a quoted word), when tone is the hook.
- Anything else is a caption, and a captioned image means the idea was not strong enough.
- **Pairing grid.** Before rendering, the agent writes the title × image pair as one sentence:
  "*[Image shows] X; [title asks or says] Y; the click resolves Z.*" If Z is the same as X or Y, the
  pair is redundant.
- **Chucky (MrBeast's team).** Thumbnail, title and opening are "one connected experience". Matching
  different thumbnails with different titles keeps the promise authentic
  [practitioner opinion: https://blog.youtube/creator-and-artist-stories/chucky-mrbeast-dynamic-thumbnails-video-ab-youtube-algorithm/,
  search extract].

### 1.6 Curiosity gap vs clarity

- **The clarity floor.** The viewer must know *what the video is about* within one second. The gap
  is about *why/how/what happened*, never *what is this?*
- **Ad rule of thumb [inference].** Be clear about the subject and withhold the resolution. Business
  and finance audiences punish ambiguity about the subject more than entertainment audiences do.
- **Galloway's "action and curiosity loops".** Keep the action clear and easy to see, and appeal to
  the target audience [practitioner opinion: interview summaries,
  https://medium.com/@ammarsheikhs/meet-the-godfather-of-youtube-strategy-paddy-galloway-interview-fcfc652bec2c].
- **Veritasium ("Clickbait is Unreasonably Effective", 2021).** Derek Muller distinguishes accurate
  but enticing packaging ("legitbait") from misleading "clicktraps". He found his own predictions
  about which simple title would win were wrong [secondary summaries:
  https://www.veritasium.com/videos/2021/8/17/we-need-to-talk-about-clickbait;
  https://gigazine.net/gsc_news/en/20210830-clickbait-effective/].
  - **Lesson.** Even expert intuition about winners is unreliable. Test propositions, and keep the
    promise true.

---

## 2. Genre differences: packaging by audience intent

All [inference], built on THUMBNAIL_INTELLIGENCE §3 and not repeating its archetype lists. The
question here is **which register and which moves** suit each genre's audience intent.

| Genre | Viewer intent at click | Register that earns trust | Best moves | Risky moves | Text policy |
|---|---|---|---|---|---|
| **Business documentary** (company rise and fall) | "Tell me a story with heroes, villains and money" | Cinematic: real logos and products (editorial use), ad-lit objects, real founders (rights) | M4 wrong detail, M6 split object, M9 pair, M8 chart-as-landscape | M5 impossible objects that look like sci-fi; anything cartoonish for premium audiences | 0–2 words; a number or a loaded verb ("COLLAPSE" only if literally true) |
| **Finance / markets / personal finance** | "Help me understand, and protect or grow my money" | Clean, high-key, trustworthy; tactile money objects *used freshly* | M7 intimate abstract (rates as a dial), M2 X-made-of-Y, M3 scale | Fear imagery (crashing red arrows, burning money); cliché coins | A number or a short claim; avoid stock-ticker aesthetics, which is the "slide" look |
| **History** | "Make the past vivid and surprising" | Painterly, engraved or illustrated; maps as *objects*; period materials | M8 map-as-object, M14 frozen moment, M13 character, M10 idiom | Photoreal generated "historical photos" (authenticity and policy risk) | A date, a place or none |
| **Technology** | "Show me how it really works, or what is about to change" | Clean 3D product render, cutaway, macro of hardware | M7 macro, M4 wrong detail, M3 scale (a chip as a city) | Glowing circuit-brain clichés; "hacker in hoodie" | A spec or a single noun |
| **Psychology / education / ideas** | "Teach me something counter-intuitive about me or the world" | Editorial illustration (New Yorker / Economist register), flat or gouache, witty | M11 negative space, M10 idiom, M5 impossible object, M1 substitution | Brain-with-gears; stock faces in distress | Often none; the image *is* the idea |
| **Illustrated entertainment** | "Make me laugh while I learn" | Our own character style, crude-on-purpose or bold flat | M13 character, M10 idiom (gag), absurd tableau (A16) | Overpolished 3D (loses the "made by a funny person" signal) | Hand-lettered label or none |

**Audience-intent consequences**
- **Search vs browse.** Searchers read the title first [practitioner opinion, Jake Thomas via
  Creator Science, search extract: https://podcast.creatorscience.com/jake-thomas-2/]. Browse
  viewers react to the image. For evergreen how/why topics (search-heavy), make the subject
  unmistakable. For story topics (browse-heavy), lead with the violation.
- **Premium vs mass.** Premium business and essay audiences respond to restraint. Mass-entertainment
  audiences tolerate more noise. Our owner's taste and the "advertising / editorial" brief point to
  the premium register. Restraint must still contain an idea, or it becomes "dark and generic".

---

## 3. What is actually known about thumbnail performance

### 3.1 First-party (YouTube) facts beyond THUMBNAIL_INTELLIGENCE §1

- **Test & Compare optimises watch time, not CTR.** The newer help page says YouTube "optimizes
  tests for overall watch time over other metrics, like click-through-rate". If there is no clear
  winner, "the first title or combination you uploaded is shown to everyone"
  [primary, search extract: https://support.google.com/youtube/answer/16391400].
  - The YouTube blog explains why: watch time combines clicking and retaining
    [primary, search extract: https://blog.youtube/creator-and-artist-stories/renes-top-five-june-14-2024/].
- **Dynamic / segment-level thumbnails.** In Creator Insider interviews, YouTube describes a mode
  where three thumbnails are served to different audience segments based on what works for each.
  Traffic starts random and shifts toward winners by segment.
  - Galloway: "different audiences may need different thumbnails" [primary, search extract:
    https://blog.youtube/creator-and-artist-stories/creator-insider-paddy-galloway-youtube-ab-testing-ask-studio/;
    secondary: https://www.netinfluencer.com/youtubes-dynamic-thumbnails-will-shift-traffic-toward-winning-images-by-viewer-segment-discovery-lead-says/].
  - **Status is unclear.** Sources disagree on launch dates.
  - **Implication [inference].** Three *genuinely different propositions* become even more valuable.
    A segment-serving system can only exploit diversity that exists.
- **Video A/B (testing whole edits)** was demonstrated, with retention curves and a 7-day decision
  window [secondary, search extract]. It is not yet relied on here.

### 3.2 Practitioner claims (what the best teams say they do)

- **MrBeast team (Chucky).** They make many versions before publishing and swap early if needed;
  one report says "up to 50 per video". They design "for the person scrolling, not for himself".
  [practitioner opinion, via the YouTube blog interview and secondary coverage:
  https://www.socialmediatoday.com/news/youtube-shares-insights-mrbeasts-team-creates-compelling-thumbnail/709817/].
  - MrBeast publicly credited A/B testing with showing that closed-mouth expressions won on his
    channel [secondary: https://benzinga.com/z/34302425; a channel-specific anecdote, not a law].
- **Paddy Galloway.**
  - Packaging is the leverage point.
  - Make about 3 thumbnails per video.
  - Study outliers in your niche, and brainstorm around videos at roughly 3× the channel average.
  - Turn an outlier idea into a repeatable format.
  - Packaging borrows recognisable elements and adds an unexpected twist (he cites Johnny Harris's
    "$25K vs $25M" three-tier comparison).
  - [practitioner opinion, via summaries:
    https://www.colinandsamir.com/resources/the-new-rules-of-youtube-from-paddy-galloway;
    https://podcast.creatorscience.com/paddy-galloway/; https://threadreaderapp.com/thread/1874513765762531734].
    The 3× figure needs checking against the original.
- **Jay Clouse / Creator Science.** "If the title and thumbnail can't make an idea clickable for the
  audience, it's not an idea anymore". Episodes with David Altizer (thumbnails for non-designers:
  "balance and composition" first) and Richard of 1of10 (title-angle methods, composition, changing
  packaging after publish) [practitioner opinion, show notes:
  https://podcast.creatorscience.com/david-altizer/; https://podcast.creatorscience.com/richard-1of10/].
- **On AI thumbnails.** There is no large independent evidence that viewers penalise AI thumbnails
  as such.
  - The consistent practitioner view: AI thumbnails "look alike" and "feel hollow". Use AI to
    *execute* an idea, not to decide it
    [practitioner opinion: https://uppbeat.io/blog/creator-questions/are-ai-thumbnails-putting-viewers-off-your-videos;
    https://vidiq.com/blog/post/ai-thumbnail-makers-destroying-youtube].
  - Single-creator A/B anecdotes go both ways [secondary].
  - **This is the owner's complaint, stated by the industry.** The fix is the idea stage, not a
    better model.

### 3.3 Evidence vs folklore

| Claim | Status |
|---|---|
| Test & Compare picks by watch time, not CTR | **Evidence** [primary] |
| Higher CTR = more views | **Folklore as stated.** Big videos often have *lower* CTR because of broad impressions (THUMBNAIL_INTELLIGENCE §1.2) [primary] |
| Faces always win | **Folklore.** Common in breakouts, barely separate breakouts from underperformers (Eden; see THUMBNAIL_INTELLIGENCE §2.7) [secondary] |
| ≤3 words of text | **Weak evidence.** Correlational (vidIQ); conflicting vendor advice |
| Red arrows and circles raise CTR | **Folklore.** No controlled public evidence found [inference] |
| Specific colours (yellow, red) win | **Folklore.** Contrast with the feed matters, not a hue [inference] |
| AI thumbnails underperform | **Unproven.** Anecdotes both ways [secondary] |
| Multiple distinct variants + testing improves outcomes | **Practitioner consensus**, consistent with how Test & Compare works [primary + practitioner] |
| Packaging the idea *before* production matters most | **Strong practitioner consensus** (MrBeast guide, Galloway, Clouse) [practitioner opinion] |

### 3.4 CTR vs views, and the outlier-vs-baseline method

- **CTR is a ratio conditioned on who saw the impression.** Views = impressions × CTR, and
  impressions depend on how the system rates satisfaction. A thumbnail can lower CTR and raise views
  by earning wider distribution.
- **Outlier score.** vidIQ defines it as a video's views relative to the *channel's average* in a
  similar timeframe. Example: 10,000 views on a channel that usually gets 1,000 = 10×
  [primary: https://support.vidiq.com/en/articles/9660010-outliers, search extract].
  - Some tools use the median instead
    [secondary: https://intercom.help/getvamos/en/articles/16934858-the-outlier-score].
  - Folklore thresholds: 3× notable, 5× viral [secondary].
  - The 1of10 formula was not found this session.
- **Method for us [inference]**
  - Use the **median of the channel's last 20–30 long-form uploads at equal age** (e.g. views at day
    7 or day 28), not lifetime. The median resists the viral tail.
  - Compute `outlier = views_at_age / channel_median_at_age`.
  - Collect outliers ≥3× from 20–50 channels in our niches *and adjacent niches*. Galloway-style
    angle borrowing works across niches.
  - **What we log:** the *proposition* and the *move*, e.g. "M9 pair: luxury vs bankruptcy". Never the
    layout.
  - Outlier research needs view counts only, from public APIs or text. It requires no image downloads,
    consistent with our restrictions.
  - **Caveat.** Outliers mix topic, timing and packaging. Treat a pattern as a hypothesis for Test &
    Compare, not a rule.

---

## 4. Channel-level packaging analysis (text sources and memory; no images viewed)

**Read this first.** Very little *written* analysis of these channels' thumbnails exists. The search
turned up mostly freelancer listings that sell "X-style" thumbnails, analytics pages and generic
guides.
- Rows marked **[inference, unverified]** describe each channel's look *from training-time memory*.
  They may be outdated or wrong; channels change styles. A human must verify them by looking.
- Every "learn" column states a *principle*. Imitating palette, layout, characters, typography or
  mascots is prohibited (`docs/research/CHANNEL_IDENTITIES.md`).

| Channel | Packaging strategy (as described) | Distinctive | Learn, without imitating |
|---|---|---|---|
| **fern** | Faceless "armchair documentaries", 4M+ subs [secondary: https://www.pluggedin.com/youtube-reviews/fern/]. Thumbnails described as moody 3D-rendered scenes and dioramas; a "mystery board" 3D look later widely copied [secondary: https://gist.ly/youtube-summarizer/the-origin-story-of-fern-behind-the-scenes; many Fiverr "fern-style" listings, e.g. https://fiverr.com/swedensamuel/make-3d-documentary-thumbnail-like-fern] | A *rendered world* that makes non-visual stories tangible; style so recognisable it became a freelance genre | A coherent **rendered register** (one lighting model, one material palette) is an identity. Our generated route can own *its own* register. **Warning:** the "dark cinematic 3D" look is now saturated, so copying it is exactly "dark generic" |
| **MagnatesMedia** | "Mini movies about business & money"; heroes and villains; ~1.9M subs [secondary: https://vidiq.com/youtube-stats/channel/@MagnatesMedia/about/; https://outlierkit.com/resources/faceless-business-documentary-channels/]. [inference, unverified] Real executives or founders cut out with strong expression, brand marks, very short text, dramatic grade | Business as *drama with characters* | Cast a **protagonist** (person-type or company-as-character) with a stake. For us, real faces need rights; prefer M13 or M4 |
| **James Jani** | Long investigative documentaries; freelancers describe a "Premium Documentary" aesthetic: "dark backgrounds, bold contrasting text, mysterious lighting" [secondary: Fiverr listings; https://recapio.com/digest/how-james-jani-beat-the-youtube-algorithm-documentary-by-magnatesmedia] | Exposé tone; restraint; a single figure or symbol | Restraint works **with an accusation in the image**. Without one, the same look is the "dark generic" failure the owner names |
| **Wendover Productions** | Logistics, transport, systems explainers; the Oxford Union interview admits no systematic topic choice [secondary: https://summify.io/discover/wendover-productions-sam-denby-interview-at-the-oxford-union-_q8k3q]. [inference, unverified] Clean photo or graphic of a vehicle, place or system, often with one bold word or no text, maps | Object-as-protagonist; very legible | A **systems** story can be packaged as one hero object (a container ship, a runway). The violation can be quiet if the object is precise |
| **Half as Interesting** | Same team, short absurd facts. [inference, unverified] A single odd photo, often with a deliberately low-production annotation or question | The *premise* is the joke; low polish signals fun | **Polish is a register choice.** Deliberate lo-fi can out-perform glossy for comic intent |
| **Modern MBA** | Business strategy breakdowns; ~800K subs [secondary: OutlierKit pages]. [inference, unverified] Company logos and products, clean grounds, short phrase | Analyst clarity | Close to our current failure mode: *clean but slide-like*. Learn that clarity needs an *object* doing something, not a logo on a field |
| **ColdFusion** | Tech and business documentaries. [inference, unverified] Dark, techy grade, product or person photo, short caps text | A long-held, consistent grade as identity | Identity through **grade and type** across years; novelty must then come from the concept |
| **Kurzgesagt** | Animated science; thumbnails described as "bold" and "dense with detail", with the illustration style signalling animation [secondary: https://www.kimp.io/youtube-thumbnails/]. [inference, unverified] Flat vector, saturated gradients, recurring bird characters, one cosmic or biological hero object at monumental scale | The most consistent *grammar* in edu-YouTube; a vivid palette in a dark feed | **High-key saturated illustration** is the opposite of "dark generic" and reads at tiny sizes. Our own character (M13) plus monumental scale (M3) is the transferable pattern |
| **Sam O'Nella Academy** | [inference, unverified] Crude stick-figure drawings on white, one absurd gag | Anti-polish; the joke *is* the thumbnail | Comic **timing in one frame**: set-up (familiar) plus punchline (wrong). It is the gag form of M4 |
| **OverSimplified** | [inference, unverified] Cartoon caricatures of historical figures, exaggerated expressions, flat bright colour, battle tableaux | Characters with emotion in history; series consistency | Illustrated **expression** substitutes for a host's face; history can be bright |
| **The Paint Explainer** | ~2M subs since July 2023 [secondary: https://socialblade.com/youtube/handle/thepaintexplainer/similar]; MS-Paint-style explainers of marketing tricks, paradoxes etc. [secondary: https://laughingsquid.com/marketing-techniques/]. [inference, unverified] Crude Paint drawings on white | A deliberately "amateur" medium as a brand; list or compendium formats | A **medium** (the materials of the drawing) can be the identity. Choose ours deliberately: paper cut-out, gouache, engraving, clay, rather than "AI-render default" |
| **Johnny Harris** | Map-heavy investigative journalism; Galloway uses his "$25K vs $25M" packaging as a case of familiar format plus twist [practitioner opinion, via https://www.colinandsamir.com/resources/the-new-rules-of-youtube-from-paddy-galloway]. [inference, unverified] Host face, maps, hand-annotated, paper and marker textures | The *journalist's desk* aesthetic: annotation as authenticity | **Annotation and map-as-object** (M8) read as investigation. We can annotate in our own hand-drawn grammar |
| **Veritasium** | Muller's 2021 essay on "legitbait" vs "clicktraps" [secondary: see §1.6]. [inference, unverified] Host with a real physical object or phenomenon, a counter-intuitive question | The phenomenon is shown, not described | **Show the counter-intuitive thing happening** (M14 frozen moment) |
| **PolyMatter** | Evan teaches a Skillshare class: "What makes a good thumbnail?", design basics, advanced design, mistakes, testing [secondary: https://classcentral.com/course/skillshare-make-great-youtube-thumbnails-35023]. [inference, unverified] Clean flat-graphic thumbnails, a bold single object or symbol on solid colour | Editorial-infographic register | Proof the **flat-graphic register** can avoid "slide" if it has one witty object (M1, M11). The class outline itself is a good rubric checklist |
| **Economics Explained** | [inference, unverified; low confidence] Country or economy subjects with flags, maps and a narrator persona | Country-as-character | The nation or economy can be personified (M13 or M10). Test before relying on it |
| **Real Engineering** | [inference, unverified] Clean renders of machines (aircraft, rockets) on simple grounds | Engineering precision as aesthetic | **A precise hero render** with a single anomaly (M4) suits tech |
| **Asianometry** | [inference, unverified] Plain, low-design thumbnails: a chip, a fab or archival photo with a short title | Topic authority beats polish for a niche expert audience | For high-intent niche audiences, **specificity of subject** beats craft. Do not over-design deep-dive topics |

**Cross-channel patterns [inference]**
1. Every durable channel has a **register** (rendered 3D, flat vector, crude drawing, journalist's
   desk, film still) that is a *choice about medium*. Ours currently defaults to "whatever the model
   does", which is no choice.
2. Comic and illustrated channels deliberately *under*-polish. Premium documentary channels
   *restrain*. Both are decisions. "Dark" is only a register when paired with an accusation or
   mystery in the image.
3. Faceless channels replace the face with **a protagonist object or an original character**.

---

## 5. Tools: making the original image, then finishing it ourselves

### 5.1 Image models available via OpenRouter today [primary, API response, 2026-12-13]

The OpenRouter `/api/v1/images/models` catalog lists 65 image models. The relevant ones are below.
"Refs" = maximum reference images; "BG" = transparent-background option. Prices are from
`/endpoints`. Token-priced models cost per output token; convert with a test call before budgeting.

| Model id | Refs | Transparent BG | Price (OpenRouter) | Role for us [inference unless noted] |
|---|---|---|---|---|
| `openai/gpt-image-2.6-sunburst` | 16 | yes | tokens ($30/M output image tokens, $8/M input image) | Top of Arena overall and photoreal (rating ~1,430 for 2.5 Sunburst) [secondary: https://arena.ai/leaderboard/text-to-image]. Best **prompt adherence** for complex metaphors (AIM-T2I: 2.6 Sunburst 0.75 vs FLUX 3 0.55, secondary). **Default for idea-dense concepts (M5, M9, M10)** |
| `openai/gpt-image-2.6-flare` | 16 | yes | same rates, faster | Draft tier for idea sketches |
| `openai/gpt-image-2` | 16 | no | tokens; quality low→high moves cost from $0.006 to $0.211 [secondary: OpenRouter blog] | Cheap drafts at low quality |
| `google/gemini-nano-banana-3` (new 2026-12-08) | 14 | yes | tokens ($30/M output) | Successor to Nano Banana 2.1. Strong **edit / reference** workhorse; relight and consistency. Gemini 3 Pro Image led Arena-T2I-Hard faithfulness (85.5%) [secondary, NeurIPS slide] |
| `google/gemini-nano-banana-2.1`, `google/gemini-3-pro-image` | 14 | no | tokens | Edits and compositing passes |
| `bytedance-seed/seedream-5-5` | 10 | yes | **$0.02/image ($0.035 high-res); $0.008 per input image** | Best price for quality in photoreal and 3D; **default for M2/M3/M4 object renders** |
| `black-forest-labs/flux-3-1-image` | 10 | no | **from $0.0075 (1K low)** up by resolution and quality | Cheapest frontier photoreal; volume exploration |
| `black-forest-labs/flux-3-image-klein` | 10 | no | $0.008–0.036 by size | Cheap drafts; open weights (see licences) |
| `recraft/recraft-v4.1-pro` / `-vector` / `recraft-v4-styles(-pro)` | 1 / 10 for styles | no | $0.21 (V4.1 Pro); styles-pro $0.10 + $0.005/ref | **Editorial flat illustration and vector**, style lock from 1–10 reference images; SVG output for M11 negative-space work |
| `qwen/qwen-image-3-pro` | 3 | no | $0.04 (1K), $0.075 (2K) | Hosted Qwen; precise small detail |
| `krea/krea-2-large` | 1 | no | $0.06; moodboards $0.07 | "Raw", less-AI-glossy photographic look (per description). Useful against the "AI sheen" |
| `meta/muse-image` | 10 | no | $0.01 | "Agentic" multi-step generation (per description); try for compositional instructions |
| `microsoft/mai-image-2.7` | 5 | yes | tokens | Alternative with transparent output |
| `sourceful/riverflow-v2.6-pro` | 10 | yes | n/a | Design-oriented; transparent output |

**Notes**
- **Parameter support varies by model.** Some models accept only `aspect_ratio` and `resolution`.
  GPT image models add `quality`, `background`, `output_compression`. Seedream, FLUX and Qwen accept
  `seed` (Seedream 5.5 does not list `seed`).
- **Native transparent-background output** (GPT image 2.5/2.6, Nano Banana 3, Seedream 5.5, MAI 2.7,
  Riverflow) removes our worst compositing failure: matte halos.
- **API surface.** OpenRouter says *new* image models are added only to its dedicated Image API, while
  existing ones remain on chat completions [secondary, search extract:
  https://openrouter.ai/blog/announcements/image-api/]. Our provider should target the Images API.
- `docs/research/GENERATION_MODELS.md` covers the same families on fal.ai. Prices differ by host.

### 5.2 Licences and training restrictions (commercial YouTube use)

| Model / source | Output commercial use | Training restriction / caveat | Label |
|---|---|---|---|
| Hosted APIs generally (OpenAI, Google, BFL, ByteDance via OpenRouter) | Generally permitted for paid production APIs | **Google:** "Preview" models must not be used in production, and Cloud preview terms bar commercial use and disclosure of output for some products. Check each model's GA status. SynthID invisible watermark on Google outputs | [primary, search extract: https://ai.google.dev/gemini-api/terms; https://cloud.google.com/trustedtester/aitos] |
| ByteDance Seedream (BytePlus ModelArk direct) | API terms not retrieved | The ModelArk *Playground* is "internal business and non-commercial use" only; Asset-Library reference outputs are internal only. **Use via an API provider and keep the terms snapshot** | [primary, search extract: https://docs.byteplus.com/en/docs/modelark/Terms_and_Conditions] |
| FLUX.2 [dev] / FLUX.2 klein 9B weights (self-host) | Outputs "for any purpose (including commercial)" | Weights non-commercial, so **self-hosting them in a business pipeline needs a BFL commercial licence**. HF discussion flags ambiguity | [primary: https://bfl.ai/legal/non-commercial-license-terms; https://huggingface.co/black-forest-labs/FLUX.2-dev] |
| FLUX.2 klein 4B | Commercial OK | **Apache-2.0** weights | [primary: https://bfl.ai/blog/flux2-klein-towards-interactive-visual-intelligence] |
| Qwen-Image, Qwen-Image-Edit-2511, **Qwen-Image-Layered** | Commercial OK | **Apache-2.0**. Layered decomposes an image into RGBA layers | [primary: https://huggingface.co/Qwen/Qwen-Image-Layered; https://huggingface.co/Qwen/Qwen-Image-Edit-2511] |
| Qwen Image 2.x / 3 (hosted) | Per Alibaba Cloud terms (not checked) | Reportedly API-only | [secondary] |
| Ideogram (hosted) | Commercial use allowed | No training competing models on outputs | [primary, search extract: https://ideogram.ai/licensing/] |
| Ideogram 4 / 4.6 Dev open weights | **Non-commercial** unless a paid self-host licence is bought | Press release said "commercial licence"; the HF gate says non-commercial. **Conflict.** Treat as non-commercial | [primary + secondary: https://ideogram.ai/news/ideogram-4.0/; HF discussions] |
| Recraft | Paid plans: full ownership and commercial rights; free tier owned by Recraft | **Outputs may not be used to train any AI model** (affects LoRA training on Recraft outputs) | [primary, search extract: https://www.recraft.ai/docs/plans-and-billing/commercial-rights-and-ownership] |
| IC-Light (relighting) | V1 OpenRAIL-M; **V2 non-commercial** | Check the repo LICENSE | [secondary: https://comfyui-wiki.com/en/models/ic-light] |
| Depth Anything V2 | **Small only Apache-2.0**; Base/Large/Giant CC-BY-NC | | [primary via README extract: https://github.com/DepthAnything/Depth-Anything-V2] |
| BiRefNet | MIT (secondary) | Verify the repo | [secondary] |
| SAM 3 | Custom Meta licence, gated | Review before commercial use | [secondary] |

**Training rule for us [inference].** If we train a style LoRA for our thumbnail register, train it
only on images we own outright: our own renders from models whose terms permit training on outputs.
**Not on Recraft outputs**, and not on scraped thumbnails.

### 5.3 Techniques that turn a generation into a designed thumbnail

[inference unless cited; extends THUMBNAIL_INTELLIGENCE §6.4]

1. **Idea sketch first, cheap and plural.** Generate 4–6 *low-quality drafts* per concept with a fast
   model: `flux-3-1-image` at 1K low ($0.0075), `gpt-image-2.6-flare`, or `seedream-5-0-flash`.
   - Show the critic the drafts at **168×94 and 320×180**.
   - Only the winning composition proceeds to a high-quality render.
   - This is Niemann's "endless iterations" at machine cost.
2. **Prompt as an art-direction spec, not a scene description.** Structure:
   `[move] [protagonist object + violation] · [material/finish] · [camera: lens, angle, crop] ·
   [lighting: type + direction + meaning] · [ground: colour/value, empty] · [register/medium] ·
   [negative: no text, no logos, no people unless specified]`.
   - Name the *medium* explicitly ("gouache editorial illustration", "studio product photograph on
     seamless paper", "clay-render 3D") to escape the default "cinematic AI" look.
   - Name **mid-key or high-key** when the punchline is not mystery.
3. **Layered generation.** Generate the protagonist **on a transparent background** (GPT image 2.6,
   Nano Banana 3, Seedream 5.5) and the ground separately, simpler, possibly as flat colour.
   - Then compose ourselves. This gives exact control of scale (M3), placement (the text side), the
     figure–ground moat, and clean edges.
   - **Qwen-Image-Layered** (Apache-2.0, self-host) can decompose a single generated scene into RGBA
     layers when a one-pass scene is better.
4. **Reference conditioning.** Pass 1–3 references:
   - our **style plate** (register and palette)
   - for M13, our **character sheet**
   - optionally a **composition sketch**: a crude block layout we draw programmatically (protagonist
     box, reference box, text side)
   - Multi-ref models (GPT image 16, Nano Banana 14, Seedream 10, FLUX 3.x 10) follow block layouts
     well enough to lock composition.
   - **Never pass third-party thumbnails as references.**
5. **Inpainting and outpainting for composition.**
   - Outpaint to create the calm text side, rather than asking the model to leave space (models
     centre subjects).
   - Inpaint the *single wrong detail* (M4) as a second pass on a clean product render. This is far
     more reliable than asking for the anomaly in one prompt.
6. **Depth and segmentation for compositing.**
   - Depth Anything V2 *Small* (Apache) gives a depth map for depth-of-field and haze on the ground.
   - BiRefNet or native alpha for the matte.
   - Contact shadow from the depth or alpha.
   - **Relight** the cut-out to the ground's key direction with an edit model ("relight from left,
     warm rim"). Prefer Nano Banana / Seedream edit over IC-Light V2, which is non-commercial.
7. **Finishing (ours, deterministic).**
   - Unify grade.
   - Uniform grain.
   - One accent colour.
   - Typography in our font.
   - Hand-drawn annotation layer if the grammar uses one.
   - Output-sharpen at 1280×720.
8. **Upscaling.** Generate at 2K where the price allows. Otherwise use a commercial-safe upscaler
   (Real-ESRGAN, BSD-3 [inference], or the model's own high-res tier). Downscale to 1280 with a
   quality resampler. Upscaling cannot add an idea; spend the money on drafts instead.

### 5.4 Open-source repos and agent skills worth knowing (search extracts; GitHub API blocked)

- **Thumbnail "skills" for Claude Code** exist, e.g. `aabrole/claude-video-thumbnail-skill` (MIT,
  4 concepts at once), `charlie947/social-media-skills` (youtube-thumbnail),
  `kenneth-liao/ai-launchpad-marketplace` (brand-consistent thumbnail skill),
  `SamurAIGPT/Generative-Media-Skills` [secondary, search extract: https://github.com/aabrole/claude-video-thumbnail-skill;
  https://skills.sh/charlie947/social-media-skills/youtube-thumbnail].
  - From descriptions, they are **"high-CTR" checklist generators** (face, bold text, contrast).
  - **Do not adopt them.** They encode exactly the generic grammar we want to leave. At most, read
    them for prompt plumbing.
- A **"galloway-youtube-outlier-packaging"** skill is listed on skills.sh, explicitly unaffiliated
  with Galloway [secondary]. The outlier method in §3.4 covers what it does.
- **Useful infrastructure:**
  - **Qwen-Image / -Edit-2511 / -Layered** (Apache-2.0; https://github.com/QwenLM/Qwen-Image), the
    commercial-safe self-host stack.
  - **FLUX.2 klein 4B** (Apache-2.0), fast local drafts.
  - **ComfyUI** for layered, inpaint and outpaint graphs (we already have `studio/providers/comfyui.py`).
  - **BiRefNet** (matte).
  - **Depth Anything V2 Small** (depth).
- **Design methodology to adopt (not code).**
  - The **Phillips & McQuarrie** structure/meaning grid as the critic's vocabulary.
  - **Niemann's** "punchline first, many iterations".
  - **Mouly's** "what does the image say?"
  - **Abbott's** single-line twist for typographic concepts.
  - These are encoded in §1.3 and §6.

### 5.5 Concrete recommendations for the pipeline [inference]

1. **Add an "image idea" stage** (`studio/thumbnail_ideas.py` or inside `thumbnail_concepts.py`)
   between concept and render.
   - For each shortlisted concept, the art-director agent answers §1.2 Q1–Q10.
   - It proposes **3 image ideas using 3 different moves** (§1.3).
   - It produces a brief (§6.1) for each.
2. **Extend `ThumbConcept`** with `move`, `familiar_object`, `violation`, `register`, `lighting_meaning`,
   `value_plan`, `decode_5_words` and `title_job`. Keep `visual` as the human-readable summary.
3. **Replace `generated_prompt()`** with a brief-to-prompt compiler (§5.3 item 2). It forbids the
   literal-scene form and requires a named medium and key.
   - Stop hard-coding "strong single light source". Choose lighting from the punchline.
   - Default to **mid- or high-key** unless the punchline is mystery or threat.
4. **Draft → critique → finish loop.**
   - 4–6 drafts per idea on a cheap model (FLUX 3.1 low ~$0.0075, or GPT Image 2.6 Flare).
   - Downscaled contact sheet → critic (§6.2) picks one or rejects all.
   - Final at high quality on GPT Image 2.6 Sunburst (idea-dense) or Seedream 5.5 (object renders),
     *with transparent background for the protagonist*.
   - Our compositor finishes it.
   - Budget: ~$0.05 of drafts + ~$0.05–0.25 final per thumbnail.
5. **Reframe the typographic and chart routes.** They must carry a *twist* (Abbott) or a
   *physicalised chart* (M8). A flat chart on a dark field should fail the critic as "slide".
   Add a code check: chart or typographic route with no `move` → flag "slide risk".
6. **Register as identity.** Add to `ThumbnailGrammar` a `register` (medium) and `key` (low/mid/high),
   plus a **style plate** reference image generated once per property and passed to every
   generation. Identity lives in register + type + accent. The idea changes every time.
7. **Ban list in code.** Lowercase match of clichés (§1.3) in `visual` or `violation` raises an
   originality flag.
8. **Licence gate in the provider.** Allow-list model ids for commercial use. Record the model id,
   terms URL and date in the rights ledger (already partially done). Block NC weights (FLUX.2 dev,
   klein 9B, Ideogram 4 OSS, IC-Light V2, Depth Anything V2 L) in self-host graphs unless licensed.
9. **Outlier log.** A small script and table that records *proposition + move* of ≥3× outliers in our
   niches from public view counts. No images are stored.
10. **Learning loop.** Log Test & Compare results by `move` and `register`, not by colour. After about
    20 videos, the critic's priors can weight moves per genre.

---

## 6. Art-director brief template and critique rubric

### 6.1 Brief template (one per image idea; the agent fills it in, ~150 words)

```
CONCEPT ID / ARCHETYPE / MOVE:   C3 / A05 contradiction pair / M9 juxtaposition
PROPOSITION (≤12 words):         The cheapest burger chain owns the most expensive real estate.
PUNCHLINE (feeling + fact):      Amused disbelief: the burger is the side business.
PROTAGONIST (a thing):           A fast-food burger in its paper wrapper
FAMILIAR OBJECT(S):              Burger; property deed / house keyring
VIOLATION:                       The burger sits on a velvet jeweller's tray beside a house key, lit like a ring
WHY ONLY THIS VIDEO:             Thesis = franchise real-estate model (scene 4 explains it)
DECODE IN 5 WORDS (no title):    "Burger sold like luxury property"
TITLE (and its job):             "The Burger Company That's Really a Landlord" — names the twist the image implies
THUMBNAIL TEXT (job or none):    none
REGISTER / MEDIUM:               Studio product photograph, jewellery-ad lighting
KEY / VALUE PLAN:                Mid-key; deep-green velvet ground (dark), burger brightest, brass key mid
COLOUR:                          Green ground vs warm burger; accent = brass on the key only
LIGHTING (and meaning):          Soft top key + crisp rim = "precious object"
COMPOSITION:                     Burger at 45% frame, right third; key small, lower-left of burger; left third empty for safety
CAMERA / CROP:                   85mm, slightly above, crop the tray edges out of frame
LAYERS:                          (1) burger RGBA, (2) key RGBA, (3) velvet ground, (4) contact shadows, (5) grade + grain
MODEL PLAN:                      Drafts: flux-3-1 low ×4; final: seedream-5-5 transparent BG; ground: flat generated texture
MUST NOT:                        Real brand logos; text in image; implying fraud; hands
DELIVERED IN CUT:                Scene 4 (franchise lease model), data figure in scene 5
```

### 6.2 Critique rubric: idea strength and craft (not checklist QC)

Score 0–3 per criterion. 0 = absent, 1 = generic, 2 = good, 3 = excellent.
- **Pass rule:** ≥22/33 with **Idea ≥2 and Decode ≥2**.
- The critic must write one sentence of evidence per score, and the "excellent" anchor it compared
  against.
- **Run technical QC (THUMBNAIL_INTELLIGENCE §5.2) separately. It cannot rescue a weak idea.**

| # | Criterion | What "excellent" (3) looks like | What "generic" (1) looks like |
|---|---|---|---|
| 1 | **Idea (the image says something)** | The picture makes an *argument* about this story; Mouly's "what does it say?" has a one-sentence answer that is the thesis | The picture shows the topic (a bank, a chart, a CEO) and says nothing |
| 2 | **Surprise / violation** | One deliberate wrongness the eye catches within a second and the brain wants resolved | Nothing is wrong; it could be stock |
| 3 | **Decode speed** | A stranger names it in ≤5 words at 168 px without the title | Needs the title or a caption to make sense |
| 4 | **Specificity** | Could not belong to a competitor's video on the same topic | Interchangeable across the niche |
| 5 | **Title partnership** | Image and title each carry half; together they create one precise question | Both say the same thing, or they pull in different directions |
| 6 | **Truth of the promise** | The violation is literally argued or shown in the video; emotion is proportional | Overstates; the drama is not in the video |
| 7 | **Silhouette and hierarchy** | Threshold-to-black at 168 px still shows the protagonist; 1 + 1 + 0 elements | Several equal shapes; busy ground |
| 8 | **Light, colour and key serve the punchline** | Lighting and key express the meaning (precious, interrogated, playful); one accent on the anomaly | Default dark "cinematic"; accent spread everywhere |
| 9 | **Craft integrity** | Edges, shadows, light direction and grain unified; reads as *made*, not generated; no AI tells | Halos, mismatched light, waxy surfaces, over-detail |
| 10 | **Register and identity** | Clearly ours (register, type, accent) yet unlike our last 5 thumbnails in idea and move | Template clone, or off-brand |
| 11 | **Feed presence** | In a mock grid of neutral blocks, it is the first tile the eye goes to *and* the cleanest | Disappears, or shouts without clarity |

**Slate-level checks (in addition to THUMBNAIL_INTELLIGENCE §5.3–5.4)**
- The three finalists use **three different moves** *and* at least two registers or keys.
- At least one finalist has **no thumbnail text**.
- If every finalist scores ≤1 on *Idea*, reject the slate. Return to §1.2 with "missing punchline",
  not with "try different colours".

---

## 7. Where this plugs into the existing pipeline

```
thesis → audience proposition → 8 concepts (archetype families)         [exists]
      → concept critic → shortlist 3                                   [exists]
      → NEW art-director stage: §1.2 questions → 3 image ideas × move   [add]
      → NEW brief (§6.1) → prompt compiler (§5.3.2)                     [replace generated_prompt]
      → drafts ×4–6 (cheap model) → 168/320 px contact sheet            [add]
      → NEW idea+craft critic (§6.2) → pick or reject-all               [add]
      → final render (transparent protagonist + ground) via OpenRouter  [extend provider]
      → our composite + type + grade + grain (thumbnail_render)         [exists, extend]
      → technical QC (THUMBNAIL_INTELLIGENCE §5.2)                      [exists]
      → Test & Compare; log by proposition × move × register            [extend]
```

---

## 8. Ten most important findings

1. **The weak point is the idea, not the model.** Our generated route sends the literal `visual`
   sentence plus a "dramatic light" suffix. Image models answer literal prompts with the average,
   stock picture. Practitioners say the same about AI thumbnails generally ("look alike", "hollow").
   Add an explicit art-director stage.
2. **Single-image ideas are built from a familiar object plus one violation.** That is how Economist,
   New Yorker and Businessweek covers and AMV ads work. Encode it as 14 named "moves" and require 3
   different moves per shortlisted concept.
3. **Favour fusion and juxtaposition at thumbnail size.** Phillips & McQuarrie's typology ranks
   replacement as the hardest structure to decode. "X made of Y", the wrong detail, scale and the
   pair decode fastest.
4. **The "slide" look is a typographic or chart route without a twist.** Abbott-style twist lines
   and physicalised charts (M8) fix it. Flag chart and typographic concepts that have no move.
5. **"Dark and generic" comes from a default key, not a register.** Choose lighting and key from the
   punchline. Mid- and high-key editorial registers stand out in feeds and read at small sizes.
6. **Test & Compare picks by watch time, and YouTube is moving toward segment-level thumbnails.**
   Three genuinely different propositions and moves are worth more than polish. Upload the favourite
   first.
7. **Use the outlier method at equal age against the channel median.** Log *proposition + move*,
   never layouts. It needs only view counts.
8. **OpenRouter now offers what the plan needs** [primary]: GPT Image 2.6 Sunburst/Flare (top
   adherence, 16 refs, transparent BG), Nano Banana 3 (14 refs, transparent BG), Seedream 5.5
   ($0.02, transparent BG), FLUX 3.1 (from $0.0075 drafts), Recraft V4 styles (editorial vector,
   style lock).
9. **Licences:**
   - Hosted outputs are generally commercial-OK. Check Google Preview status and BytePlus terms.
   - Safe to self-host: Qwen-Image, Qwen-Image-Edit-2511, Qwen-Image-Layered and FLUX.2 klein 4B,
     all Apache-2.0.
   - Non-commercial weights, so avoid self-hosting: FLUX.2 dev, klein 9B, Ideogram 4 OSS, IC-Light
     V2, Depth Anything V2 Base and Large.
   - Recraft outputs must not be used for training.
10. **Craft comes from layered generation plus our own finishing.** Transparent-background
    protagonist, a separate simple ground, our scale and placement, relight via edit model, grade,
    grain and type. Add a new idea-and-craft rubric (§6.2) that gates on Idea and Decode before
    technical QC.

## Appendix: sources consulted

- YouTube: https://support.google.com/youtube/answer/16391400 ; https://support.google.com/youtube/answer/13861714 ;
  https://blog.youtube/creator-and-artist-stories/creator-insider-paddy-galloway-youtube-ab-testing-ask-studio/ ;
  https://blog.youtube/creator-and-artist-stories/chucky-mrbeast-dynamic-thumbnails-video-ab-youtube-algorithm/ ;
  https://blog.youtube/creator-and-artist-stories/renes-top-five-june-14-2024/ (all via search extract)
- Practitioners: https://www.colinandsamir.com/resources/the-new-rules-of-youtube-from-paddy-galloway ;
  https://podcast.creatorscience.com/paddy-galloway/ ; https://podcast.creatorscience.com/david-altizer/ ;
  https://podcast.creatorscience.com/richard-1of10/ ; https://podcast.creatorscience.com/jake-thomas-2/ ;
  https://www.socialmediatoday.com/news/youtube-shares-insights-mrbeasts-team-creates-compelling-thumbnail/709817/ ;
  https://www.veritasium.com/videos/2021/8/17/we-need-to-talk-about-clickbait ;
  https://uppbeat.io/blog/creator-questions/are-ai-thumbnails-putting-viewers-off-your-videos ;
  https://vidiq.com/blog/post/ai-thumbnail-makers-destroying-youtube ; https://support.vidiq.com/en/articles/9660010-outliers
- Editorial and advertising: https://www.itsnicethat.com/features/francoise-mouly ;
  https://www.npr.org/2012/05/01/151688634/blown-covers-not-ready-for-the-newsstand ;
  https://032c.com/magazine/richard-turley-a-lazy-modernist-in-corporate-america ;
  https://www.itsnicethat.com/features/richard-turley-in-conversation-graphic-design-290719 ;
  https://www.npr.org/2016/10/31/499807738/how-does-christoph-niemann-make-art-look-effortless-with-a-lot-of-work ;
  https://www.designboom.com/art/christoph-niemann-interview/ ;
  https://www.dutchuncle.co.uk/blog/noma-bar-say-more-with-less-james-sommerville ;
  https://davidparkins.com/Economist_covers.html ; https://medium.com/the-nib/the-front-page-2f33ab69b59a ;
  https://marketingarchive.beehiiv.com/p/david-abbott-britains-finest-copywriter ;
  Phillips & McQuarrie (2004) *Marketing Theory* 4:113–36
- Channels: https://www.pluggedin.com/youtube-reviews/fern/ ;
  https://outlierkit.com/resources/faceless-business-documentary-channels/ ;
  https://vidiq.com/youtube-stats/channel/@MagnatesMedia/about/ ;
  https://socialblade.com/youtube/handle/thepaintexplainer/similar ; https://laughingsquid.com/marketing-techniques/ ;
  https://classcentral.com/course/skillshare-make-great-youtube-thumbnails-35023 ; https://www.kimp.io/youtube-thumbnails/
- Models and licences: https://openrouter.ai/api/v1/images/models (API, 2026-12-13) ;
  https://openrouter.ai/blog/insights/image-generation-models-compared/ ; https://arena.ai/leaderboard/text-to-image ;
  https://bfl.ai/legal/non-commercial-license-terms ; https://huggingface.co/black-forest-labs/FLUX.2-dev ;
  https://bfl.ai/blog/flux2-klein-towards-interactive-visual-intelligence ;
  https://huggingface.co/Qwen/Qwen-Image-Layered ; https://huggingface.co/Qwen/Qwen-Image-Edit-2511 ;
  https://ideogram.ai/licensing/ ; https://ideogram.ai/news/ideogram-4.0/ ;
  https://www.recraft.ai/docs/plans-and-billing/commercial-rights-and-ownership ;
  https://ai.google.dev/gemini-api/terms ; https://cloud.google.com/trustedtester/aitos ;
  https://docs.byteplus.com/en/docs/modelark/Terms_and_Conditions ; https://comfyui-wiki.com/en/models/ic-light ;
  https://github.com/DepthAnything/Depth-Anything-V2
- Skills: https://github.com/aabrole/claude-video-thumbnail-skill ;
  https://skills.sh/charlie947/social-media-skills/youtube-thumbnail (search extracts)
