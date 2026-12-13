# biz-0001: before vs after (re-measured with the v1.1 checks)

| Metric | Before (v1) | After (v1.1 re-cut) | Target |
|---|---|---|---|
| Full-screen text cards (share of runtime) | 55% | 0% | ≤10% |
| All coded graphics | 67% | 19% | ≤25% |
|   of which composited over media | 0% | 19% |  |
| Real media | 0% | 0% |  |
| Stylized stills / stand-ins | 33% | 81% |  |
| Slide-like frames (frame detector) | 62% | 5% | ≤10% |
| Dead-frame runs | 9 | 2 | 0 |
| Longest dead run (s) | 0.5 | 0.25 | <0.5 |
| Relevance (Claude vision, mean) | not run (no Claude credentials) | not run (no Claude credentials) | ≥0.6 |
| Beats | 18 | 31 |  |
| Average shot (s) | 3.77 | 2.79 |  |
| Visual changes / min | 19.4 | 29.8 |  |
| Acts (music changes) | 0 | 6 |  |
| Word-synced moments | 0 | 7 |  |
| Overlays on media | 0 | 2 |  |
| Designed SFX cues | 0 | 21 |  |
| Integrated loudness (LUFS) | -14.4 | -14.38 | −14 ±1 |
| Duration (s) | 67.9 | 86.6 |  |

Voice before: `{'provider': 'espeak-ng', 'method': 'chunked'}`  
Voice after: `{'provider': 'espeak-ng', 'method': 'espeak-ng:line+syllable-weight', 'test_only': True}`

Before beat types: ai_i2v 1, ai_still 6, motion_graphic 11
After beat types: ai_still 26, motion_graphic 5
