# Where B-roll comes from (and what the studio does about it)

How faceless business-documentary channels fill a screen, and how the studio fills it. These are
web research findings from December 2026: mostly creator blogs, some with affiliate interests. They
agree on the shape and disagree on prices, so check a vendor's current terms before paying.

## What these channels put on screen

A faceless documentary needs pictures almost wall to wall. The pictures come from four places, in
roughly this order of volume:

1. **Licensed stock video: most of the generic modern B-roll** (airports, offices, trading screens,
   card payments, skylines). One source estimates stock carries about 80% of the visual load.
   - Storyblocks is the usual subscription for high-output channels. Its individual licence covers
     internet use on one channel.
   - Artgrid is the pick for a cinematic look.
   - Envato Elements is the value pick; each download is licensed to one named project.
   - Free libraries such as Pexels, Pixabay, Mixkit and Coverr fill the gaps.
2. **Self-made graphics, carrying the specific claims:** recreated headlines, document and filing
   callouts, charts, maps, logos and quote cards. Slide-style, chart-led channels are mostly this.
3. **Archive and public-domain material, for history:** US government footage, Wikimedia, the
   Library of Congress, NASA. Company press kits are low risk.
4. **News broadcast clips, with high risk.** One teardown calls them "free to lift, not free to use"
   and the most common cause of copyright claims on this format. A fair-use defence needs short
   clips with real commentary, and monetised videos face a higher bar.

The trap we fell into: matching every beat to a specific archive picture. Real channels show
generic, good-looking modern stock for the *mood* of a line, and use graphics for the *facts*.

## What the studio does

| On screen | How the studio gets it | Status |
|---|---|---|
| Generic modern B-roll | Pixabay API (video and photo), with Pexels when its key works; **first in the source list** | live: run 9 found 20 of 24 beats on Pixabay alone |
| Premium stock | Storyblocks: you download clips into the inbox and the studio licenses and logs them ([Lane B](STORYBLOCKS_LANE_B.md)) | manual, by design |
| Facts and claims | The graphics kit: recreated headlines (generic type, never a real masthead), documents, charts from EDGAR, FRED and World Bank data, maps | built |
| History | Wikimedia, LOC, NASA, Smithsonian, Openverse, archive.org | live; rate limits are the bottleneck |
| News clips | **Not downloaded.** The beat is flagged for you to decide (licence it, or replace it with a recreated headline) | by policy |

### What makes stock search work

Stock libraries are tagged with everyday words ("airplane", "parked", "desert") and archives are
captioned with names ("Pinal Airpark"). Each source declares a `catalog`:

- `stock` sources get `stock_queries`: plain words, no proper nouns, no dates.
- `archive` sources get the named searches.

The vision judge decides either way, and a pick the judge never saw is marked **UNJUDGED**.

## Sources

- [Faceless Business Documentary Channels: The 2026 Format Teardown](https://outlierkit.com/resources/faceless-business-documentary-channels/) (search summary; the page is outside the build machine's network)
- [Stock Video Sites for YouTubers: Free and Paid Options (2026)](https://www.itechguides.com/which-stock-video-site-is-best-for-youtubers/)
- [10 Best Stock Footage Sites for YouTube Creators in 2026](https://www.overseeros.com/blog/best-stock-footage-sites-for-youtube-creators)
- [B Roll Footage for YouTube: 10 Places to Find It](https://vidrush.ai/blog/b-roll-footage-for-youtube)
- [Fair Dealing & YouTube: copyright exceptions](https://sprintlaw.co.nz/articles/fair-use-youtube/)
- [To Clip or Not to Clip: using video snippets](https://lawwithmiller.com/blogs/copyrights/to-clip-or-not-to-clip-the-legal-guide-to-using-video-snippets-such-as-movies-or-tv-in-your-business)
