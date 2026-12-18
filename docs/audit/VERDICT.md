# Platform verdict: four independent audits, one honest picture

*Date: 2026-12-18. Sources: [STRATEGY_AUDIT](STRATEGY_AUDIT.md), [SCRIPT_AUDIT](SCRIPT_AUDIT.md), [VISUAL_AUDIT](VISUAL_AUDIT.md) and [CODE_AUDIT](CODE_AUDIT.md). Each audit was written independently, without seeing the others' conclusions.*

## The one-paragraph verdict

We have built excellent parts. The best are:
- the fact gate;
- verified SEC and FRED data;
- the evolving-diagram system (the Forever Scale is good enough to define the channel);
- the motion engine;
- the rights ledger.

We have not built a platform. Today there are three pipelines that don't connect:
- The default video path (`studio.make`) uses the oldest script and audio stacks.
- The script engine that wins blind tests has no bridge to the video half.
- The best video we have (ep01 v8) came from a 955-line hand-written shot list that bypasses the platform almost entirely.

The scripts are mediocre, and the gate meant to catch that passes everything. Nothing has been published, so every rule we hold is still a guess.

## Scorecard

| Area | Grade | Why |
|---|---|---|
| Fact discipline, research and verified data | **A-** | Graded claim statuses, primary SEC and FRED data, honest blocking. Limited by the network allowlist. |
| Signature diagram system | **A-** | A declarative spec, physical motion, measured layout rules, an AI drafter with a repair loop. |
| Motion and transitions | **B+** | Built and working, but v8 used it on 2 of 85 shots. |
| Narrator voice | **B+** | A fixed designed voice with per-line direction. |
| **Script craft** | **D+** | Scored 6.1 (ep02), 6.6 (ep01) and 4.0 (the automated script) against a flagship bar of 8.5. No character engine. Questions are answered as soon as they're asked. Lectures sit where scenes should be. Every episode shares one template. |
| **Script gate** | **F** | Every draft "wins" because the comparison is a deliberately bland script. Absolute model scores are noise (42–97 for the same opening). |
| **Shot planning** | **F** | It doesn't exist. Every shot is hand-picked. |
| Visual variety and frame fill | **D** | 53% of frames are mostly empty navy. Three templates fill 72% of the runtime. Footage is 5%. Every camera is static. |
| Generated illustration | **C** | Clean and cohesive, but generic. Eight of nine plates share one composition. |
| Packaging (titles and thumbnails) | **D** | No current thumbnail would win the click. Eight code paths, and three visual identities in a week. |
| Orchestration, resume and caching | **D** | No single run command. Reruns crash. No render cache (renders take 3–6 minutes per minute of video). 7+ ad-hoc caches. QC findings are never routed back to the stage that caused them. |
| Distribution (Shorts, analytics, publishing kit) | **F** | None of it exists. |
| Code health | **C+** | Tests and schemas are solid. Roughly 15% of the code is dead or dormant. There are two audio stacks, dependency drift, and an 8-minute test suite. |

## The five things that matter most

1. **The scripts are the product, and they are the weakest part.** The fix is Story Engine v4:
   - a story architect that plans characters, a cause-and-effect chain, a reveal schedule, a timed curiosity map and a retention map;
   - tournaments of candidates at the moments that decide retention;
   - a table read by simulated personas, 15 seconds at a time;
   - hard checks in code;
   - judges that must pass a calibration test, with the bar set at beating our current best script instead of a bland one;
   - a directed-script output that carries visual direction line by line.
2. **One platform, not three pipelines.** That means:
   - one orchestrator over a resumable stage DAG, with QC send-backs that actually execute;
   - one content-addressed cache;
   - per-beat segment rendering, so fixing one beat takes seconds, not 50 minutes;
   - one script engine, one audio stack and one identity file.
3. **An automatic shot planner, with variety enforced as a budget rather than left to taste.** The planner gives a reason for each shot and the alternatives it rejected. Variety means:
   - about 24 moves in 7 families, with a variety budget for every 60-second window;
   - footage at least every 90 seconds;
   - hold limits for each kind of shot;
   - camera moves on at least half of the non-footage shots;
   - frame-fill checks measured from pixels.
4. **Package first, then learn from real viewers.**
   - Title and thumbnail are the first inputs to the script.
   - Three packages per video go into YouTube's built-in A/B test.
   - Publish 2–4 flagship videos a month.
   - An analytics post-mortem maps retention back onto script paragraphs and re-weights the judges.
5. **A franchise identity.**
   - "Every episode reveals a line nobody read" runs as named series (The Fine Print, The Declaration, Collateral), each with one signature machine.
   - Each episode gets a companion page with the real document and sources.
   - Later, native renders in other languages.

## Already fixed during the audit

- **The invented narrator credentials ("former credit analyst") are gone.** They risked YouTube's policy against AI personas posing as finance experts. A test now blocks them from coming back.
- **`data/` is now fully gitignored.** Downloaded third-party media had been one `git add -A` away from the public repo.

## In flight now

| Workstream | Acceptance test |
|---|---|
| Story Engine v4 (`studio/story/`) | Rebuilt ep02 beats the current ep02 at least 6/8 with qualified judges, and passes every hard check and the fact gate |
| Visual QC and variety layer (lint, pixel checks, layout export, one token source, sync checks) | Finds the known v8 violations. The planner consumes it next. |
| Run store, orchestrator, cache, segment rendering | Survives a container kill. A one-beat fix re-renders in under a minute. |
| P0 cleanup (hygiene, test speed, dead code, dependencies, rerun crash) | Suite runs in under 100 s by default. A hygiene test guards the public repo. |
| Diagram drafter, live | A diagram drafted from beats with no hand edits comes close to the hand-built Forever Scale |

## Next, in order

1. **The shot planner.** It consumes the directed script, the diagram spec, the sourced library and the variety budget. Acceptance: it regenerates ep01 with no hand-written shot list.
2. **Packaging-first stage and publishing kit:** titles, 3 thumbnails, chapters, description with sources, end screens.
3. **The first end-to-end video from one command,** with ep02 as the test case. Then publish it.
4. **The analytics feedback loop,** once you authorise it.

## Decisions only you can make

- **OpenRouter credit.** About $11 is left. A full Story Engine v4 script costs about $8, and the whole pipeline about $15–30 per flagship. I recommend a standing budget of about $40 per episode.
- **Music.** Epidemic Sound at $17 a month, or keep the open-weight generator (it reads as stock music).
- **YouTube Data API key** (free) and **YouTube Analytics authorisation:** needed for topic demand and the feedback loop.
- **Network allowlist:** courtlistener.com, documentcloud.org, latimes.com and consumerfinance.gov, for primary-source fact checks.
- **Narrator.** A human narrator for flagships would lower demonetization risk.
- **When to publish the first video.**
