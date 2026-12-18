# Studio: AI production pipeline (Phases 1–2 build)

This repo builds the back end of the platform spec. It takes a directed script through voice,
shot list, assets, mix, render and QC to an mp4, with versioned artifacts, a rights ledger and
cost logging from the first video. The creative half (idea → research → script) lives in
`studio/writers_room.py`. Everything runs on one orchestrator (`studio/run/`, docs/RUN.md):
`python -m studio make "topic" --bible B --out D` (room → back end → thumbnails → review) and
`python -m studio run "topic"` (the target stage DAG) both resume a killed or repeated run without redoing
finished stages.

Start with `docs/MORNING_REPORT.md`, then `docs/ARCHITECTURE.md`. Keys: `docs/KEYS.md`.

## Setup

```bash
python3 -m venv .venv && . .venv/bin/activate
pip install -e '.[dev]'
sudo apt-get install -y ffmpeg espeak-ng          # espeak = offline placeholder narrator
mkdir -p data && curl -L -o data/midas_small.onnx \
  https://github.com/isl-org/MiDaS/releases/download/v2_1/model-small.onnx   # depth model for parallax
(cd renderer && npm ci)                            # Remotion; needs a Chrome/Chromium (see renderer/README.md)
pytest -n 4                                        # fast suite; -m "render or model" adds the slow renders
cp .env.example .env                               # then fill in your keys (git-ignored)
python -m studio.doctor --live                     # what is ready, what is missing, what each gap costs
```

The platform runs on its own machine: every setting is an environment variable, read from `.env` at
start-up (a shell export always wins). Nothing at run time depends on the Claude session it was built in.

## Run

**A real video on your own machine** (keys in `.env`, see Setup):

```bash
python -m studio.doctor --live            # fix anything marked FAIL first
# 1. pictures first: sources real footage and photos, writes the plan, no render (minutes, cents of model spend)
python -m studio.backend fixtures/airlines_v2 --bible fixtures/channel_business.json --out runs/real --plan-only
#    progress prints one line per beat; then open runs/real/videos/biz-0001/sourcing_contact.jpg:
#    each beat's pick (source, licence, score) or why nothing qualified, with the nearest miss
#    beats that lost their pictures to a rate limit are retried at the end of the run (STUDIO_DEFER_WAIT_S)
#    footage you licensed yourself (Storyblocks): python -m studio.sourcing.brokered add ... (docs/STORYBLOCKS_LANE_B.md)
# 2. the same command without --plan-only renders, runs QC and the critic (picks are reused from the library)
python -m studio.backend fixtures/airlines_v2 --bible fixtures/channel_business.json --out runs/real
```

**Demos and fixtures:**

```bash
# Back end on the hand-directed fixture (no keys needed; placeholder images, espeak voice)
python -m studio.backend fixtures/airlines --bible fixtures/channel_business.json --out runs/airlines
#   -> runs/airlines/videos/biz-0001/{biz-0001.mp4, contact_sheet.jpg, captions.srt, run_summary.json}

# v1.1 re-cut: story arc, evidence kit over backdrops, word-synced moments, acts, sound design
python -m studio.backend fixtures/airlines_v2 --bible fixtures/channel_business.json --out runs/airlines_v2
#   add --captions word_highlight --burn-in for Shorts-style burned captions (long-form default:
#   clean captions.srt for YouTube, nothing burned in); --no-vision skips the Claude vision judges

# v1.2 re-cut: strategic source mix + autonomous media sourcing (free providers live;
#   pass --no-sourcing to use only the local library and stand-ins)
python -m studio.backend fixtures/airlines_v3 --bible fixtures/channel_business.json --out runs/airlines_v3
python scripts/sourcing_report.py runs/airlines_v3 --video biz-0001

# v1.3: editorial layer (story context, beat purpose and media role), style card art direction,
#   editor-chosen captions, themed and provenance-labelled graphics, footage ambience, critic notes
STUDIO_SOURCING_HTTP=cache STUDIO_SOURCING_CASSETTES=runs/airlines_v3_cassettes \
  python -m studio.backend fixtures/airlines_v3 --bible fixtures/channel_business.json --out runs/airlines_v13
#   -> also captions.vtt, critic_notes.md; fixtures/<name>/story.json is used when present
python scripts/source_beats.py fixtures/airlines_v3 --words runs/airlines_v3/videos/biz-0001/work/words.json \
  --out runs/source_check --compare runs/airlines_v3/videos/biz-0001/work/assets/sourcing   # re-source only, no render

# Before/after QC of two renders (like-for-like metrics, stacked contact sheets)
python scripts/compare_runs.py runs/airlines runs/airlines_v2 --video biz-0001 --out deliverables/compare

# Same, but the Director agent writes the shot list (needs Claude credentials)
python -m studio.backend fixtures/airlines --bible fixtures/channel_business.json --out runs/a2 --shotlist director

# Writers' room: opportunities -> directed script (needs Claude credentials; the `room` stage of `make`)
python -m studio.writers_room --bible fixtures/channel_business.json --opportunities notes.md --out runs/w1

# Topic -> video and thumbnails on the orchestrator (resumable; exit code = status, docs/RUN.md)
python -m studio make "how airlines borrowed against their miles" --bible fixtures/channel_business.json --out runs/miles

# v1.4: found a property (identity, LoRA decision, packaging grammar), thumbnails, LoRA plan
python -c "from studio.founder import found, save; from studio.schemas.property import PropertyBrief as B; \
  print(save(found(B(id='ledger-tales', name='Ledger Tales', premise='Witty histories of money and airlines', \
  formats=['long-form explainer'], tone=['wry'], recurring_characters=['a stout accountant narrator'], videos_per_month=8))))"
python -m studio.lora.experiment            # staged LoRA experiment costs (approval document: docs/LORA_EXPERIMENT_PLAN.md)
#   thumbnails: studio.packaging.variants(hero.jpg, "Three Words Max", identity.packaging, outdir) + qc_thumbnail
```


Claude credentials: run `ant auth login`, or set `ANTHROPIC_API_KEY`.

## Providers (env vars)

| Var | Values | Default |
|---|---|---|
| `STUDIO_TTS` | `fish` (needs `FISH_API_KEY`; voice id in the directed script / bible), `espeak` (test only: QC flags it) | `fish` if `FISH_API_KEY` is set, else `espeak` |
| `FISH_MODEL` | Fish model: `s3-pro`, `drama-3`, `s2.1-pro`, `s2-pro` (overrides the bible's `tts_model`) | bible `tts_model` (`s3-pro`) |
| `FISH_USD_PER_M_BYTES` | Fish price per million UTF-8 bytes, for cost logging (check your plan) | `15` |
| `STUDIO_ALIGNER` | `provider` (use the TTS's own word timestamps / syllable weights), `whisperx` (forced alignment; `pip install whisperx`, downloads models from Hugging Face) | `provider` |
| `STUDIO_IMAGE` | `placeholder`, `fal:<model-id>`, `fal:auto` (v1.3: the endpoint, prompt dialect and price come from the property's style card per beat; needs `FAL_KEY`) | `placeholder` |
| `STUDIO_VIDEO` | `none`, `fal:<model-id>` (needs `FAL_KEY`; `STUDIO_VIDEO_USD_PER_S`) | `none` |
| `STUDIO_MODEL` / `STUDIO_EFFORT` | Claude model id / effort for the agents | `claude-opus-5-5` / `high` |
| `YOUTUBE_API_KEY` | Scout outlier search (metadata only; nothing is ever downloaded from YouTube) | n/a |
| `STUDIO_MEDIA_SOURCES` | comma list for the sourcing agent: `pexels`, `pixabay`, `wikimedia`, `loc`, `nasa`, `archive` (free); `storyblocks`, `pond5`, `shutterstock`, `getty` (paid, not implemented: need a subscription and your go-ahead) | all free sources; ones without a key are skipped and listed in the run summary |
| `PEXELS_API_KEY` / `PIXABAY_API_KEY` | free API keys (pexels.com/api, pixabay.com/api/docs) | unset: source skipped |
| `STUDIO_ALLOW_PAID_SOURCES` | `1` to let paid connectors load at all | unset |
| `STUDIO_SOURCING_HTTP` | `live`, `record` (live + save cassettes), `replay` (cassettes only, offline), `cache` (replay what is saved, go live and save on a miss: polite to rate-limited providers on reruns) | `live` |
| `STUDIO_SOURCING_CASSETTES` | cassette folder for record / replay | `fixtures/sourcing/cassettes` |
| `STUDIO_LIBRARY` | media library root (index `library.json`, files under `sourced/`) | `library/` |
| `STUDIO_HTTP_CONTACT` | contact string appended to the sourcing User-Agent (Wikimedia asks for one; it rate-limits anonymous clients) | unset |

## Layout

```
studio/schemas/    contracts (pydantic) -> exported to schemas/*.schema.json
studio/agents/     creative, voice, director, router, assets, archivist, visual_qc, final_qc
studio/providers/  local (placeholder/espeak/synth music) and hosted (fal, Fish) back ends
studio/run/        the spine: orchestrator, run store, stage DAGs (run + make), typed artifacts, job queue
studio/{db,ledger,costlog,cache}.py                     SQLite, rights ledger, costs, content cache
studio/{parallax,audio,render}.py                       2.5D motion, mix, Remotion bridge
studio/backend.py, studio/writers_room.py, studio/make.py   stage bodies of the make pipeline
renderer/          Remotion project + motion-graphics kit (KIT.md)
fixtures/          channel bible, quality bar, the airlines test video
library/           media library: every accepted sourced asset, with licence, tags, embedding, dHash, and where it was used
styles/            v1.3 style library: one StyleCard JSON per visual family (models, recipe, consistency, type, graphics, sound)
studio/art/        style library ops (adapt, blend, invent), image briefs, model-specific prompt compiler, consistency planner, theme
studio/editorial/  story context, beat annotation (purpose, media role), clip best-window
studio/captions.py caption policy (off / emphasis / subtitles / word highlight), SRT + WebVTT
studio/agents/critic.py  selective critic: local triage, vision on a few frames, timestamped repairs
studio/sourcing/   sourcing agent: queries, provider connectors, HTTP record/replay, ranking, watermark detector, library
tests/             pytest
```
