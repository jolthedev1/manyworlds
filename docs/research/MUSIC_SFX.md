# Music and SFX: a score that follows the story (December 2026)

**Verdict.**
- **The audio layer works end to end, and its craft is what makes a video feel produced.** The craft is: a cue sheet from the script, hits on the reveal word, drop-outs on questions, endings that land on the last frame, ducking and a voice-band carve, and a −14 LUFS master. It does not depend on which model writes the notes.
- **The best open model for the notes is ACE-Step 1.5** (MIT, commercial use allowed). About $0.004 per take on a RunPod 4090, tempo honoured in 56 of 63 takes, never sings, Demucs stems for intensity layering.
- **Its music is clean, produced and on-grid, but generic.** A zero-shot audio-text model files almost every take under "corporate stock music", and caption wording does not move that.
- **Stable Audio 3 medium is the second engine.** It runs free on CPU, is more cinematic when strings lead, and sits under a community licence that needs registration.
- Either engine beats the synth bed the studio ships today by a wide margin: audiobox "content enjoyment" 3.3 for the synth bed against 7.5 for both models.
- **Against Epidemic or Artlist:** a human-composed library track is still better music. Our score is better *fitted*. The fitter, placer and mixer are model-agnostic, so the strongest setup is library stems (when owned) or a pooled best-of-N from both open models, run through this layer. See "Against Epidemic and Artlist".

## Listen first

These files are in `out/audio_demo/`. They are local outputs, not committed.

| file | what |
|---|---|
| `ep01_v7_scored.mp4` | ep01 v7, picture untouched, with the new mix: `ledger_pulse` style (modern explainer pulse, D minor, 96 BPM) |
| `ep01_style_<style>_mix.wav` | full mix (VO, score, SFX) for `ledger_pulse`, `noir_ledger` (investigative: cello, prepared piano, 84 BPM, A minor), `chamber_story` (warm chamber: pizzicato, celesta, clarinet, 90 BPM, G minor) |
| `ep01_style_<style>_score_only.wav` | the same without the VO, to judge the music itself |

The seven hits, the same in every style. Each one lands on the first syllable of the reveal word; the music drops out 0.7 s before it and re-enters on a downbeat:

| time | line |
|---|---|
| 0:09 | "…about **twenty-two billion** dollars" |
| 0:27 | "**The frequent flyer program**" |
| 0:54 | "**So put yourself across the table**" |
| 1:56 | "**It went up**" |
| 2:25 | "**So United built a cage**" |
| 3:05 | "**Then the rivals followed**" |
| 3:28 | "**The bank, though, never closed**" |

What to listen for:
- whether a hit feels earned or trailer-ish;
- whether the bed is too present under the voice (it sits about 8.5 LU under the narration);
- whether the SFX (63 in 3:57: 15 pops on number lands, 15 soft blips on lower thirds, 13 whooshes on picture-kind changes, 7 riser-into-impact pairs, a paper slide and a highlighter on the document shot) are too busy for the channel.

## What was built

`studio/score/`. Every stage is a pure function of the script, words and render plan, so a re-cut re-scores in about 3 minutes (cached music).

1. **Cue sheet** (`cues.py`).
   - Story sections (role → mood: hook/stakes tense, question suspend, discovery curious, turn reveal, escalation drive, payoff triumph, coda resolve) are grouped into cues of 14 s or more.
   - Story moments are read from the narration timing: a short line after a pause is a reveal (stronger with a figure in it); also pivots ("So…", "But…"), big spoken numbers, questions. Picture moments come from the render plan (number lands, chart reveals).
   - With restraint, the moments become **hits** (≥14 s apart, about 2 a minute), **accents**, or **drops** (questions suspend).
   - Each cue gets an intensity curve that rises into its hits, structure tags, a key, and a seed.
   - Resolution cues move to the relative major, spelled as musicians spell it (Bb major, not A# major).
2. **Generation** (`generate.py`).
   - `STUDIO_MUSIC_GEN` = `synth` | `acestep:<endpoint>[:dit]` | `sa3[:medium|sm-music]`, or several joined with `+` (pooled best-of-N across models).
   - Takes are cached by brief and seed. Each has a sidecar holding the model, licence, prompt and seed. Each becomes a rights-ledger entry (`LicenseType.generated`; SA3 entries carry a registration review note).
3. **Take choice** (`qc.py`, `pipeline.py`). Local listening proxies, then a worker-side judge.
   - Local: tempo and key versus the brief, pulse strength, bar-to-bar sameness (loop-pasting), loudness contour (does it go anywhere), band balance, hiss, clipping, dead air, and the vocal share from Demucs.
   - Worker judge: Meta audiobox-aesthetics (content enjoyment, usefulness, production complexity, production quality) and CLAP zero-shot labels.
   - Hard flags (vocals, wrong tempo, loop-pasted, clipping, dead air) sink a take. Soft flags break ties.
4. **Fitting** (`fit.py`).
   - The beat grid of the take is detected.
   - The cue is cut at its drop-outs and re-enters on the take's **next downbeat placed exactly on the reveal**: 0.0 ms error on all 7 hits in every style.
   - Stems are layered by intensity: drums enter above about 0.5 intensity, bass above about 0.3, vocals never.
   - If a take runs out, it loops on downbeats. The last cue is aligned so the take's own ending lands on the last frame.
5. **SFX** (`sfx.py`, `place.py`).
   - Procedural designs, owned outright: tick, tick-roll for count-ups, pop, ding in the cue's key, blip, whoosh, zip, riser, impact, sub drop, paper, marker. Files with a licence sidecar replace a design when present.
   - The placer reads the render plan:
     - an impact plus a riser for every hit, with the riser end-aligned to the reveal;
     - a whoosh only where the picture changes kind, at most one per 12 s and never on a hit;
     - a pop when a number lands, a tick-roll that ends on the land frame for counting numbers;
     - a pop for each bar reveal, paper plus marker on documents, zip plus whoosh on route maps;
     - a sub drop on title cards, a blip on lower thirds.
   - Variants rotate, so the same riser is not heard seven times.
6. **Mix and master** (`mix.py`, `loudness.py`).
   - Music is set relative to the VO's loudness (7 LU under, before ducking).
   - Look-ahead sidechain ducking (−9 dB, 80 ms look-ahead, so the dip starts before the word).
   - A −6 dB carve of 300 Hz–4 kHz in the music while the voice speaks.
   - The SFX bus is ducked 4 dB, except impacts and risers.
   - Room tone, end fade, then a BS.1770 master to **−14 LUFS, −1.5 dBTP** (K-weighting, gating, 4× oversampled true peak, look-ahead limiter). It agrees with ffmpeg's ebur128 within 0.1 LU.

**Measured on ep01 (all three styles):**
- −14.02 LUFS and −1.59 dBTP from our meter. After AAC in the MP4, ffmpeg reads −14.0 LUFS, −1.5 dBFS true peak, LRA 3.6.
- Narration sample-aligned with the original cut (0.0 ms lag at 0:20, 1:40, 3:20).
- Voice-band speech-to-music ratio median 26–33 dB; 10th percentile 12–18 dB.

## Models and licences

Licence fields were read from the Hugging Face API on 17 Dec 2026, and model cards checked where it mattered.

| model | licence | commercial | verdict |
|---|---|---|---|
| **ACE-Step 1.5** ([`ACE-Music/Ace-Step1.5`](https://huggingface.co/ACE-Music/Ace-Step1.5): turbo DiT + 5 Hz LM 1.7B + Qwen3-Embedding-0.6B) | MIT; the card says outputs are commercial and training data is "licensed, royalty-free/public domain, synthetic (MIDI-to-audio)". The LM is fine-tuned from Qwen3-1.7B (Apache-2.0); this is not the Qwen2.5-Omni lineage that inherited a non-commercial licence | yes | **use** (engine 1) |
| ACE-Step 1.5 XL turbo ([`ACE-Music/acestep-v15-xl-turbo`](https://huggingface.co/ACE-Music/acestep-v15-xl-turbo)) | MIT | yes | untested here: one env change (`acestep:<id>:acestep-v15-xl-turbo`) |
| **Stable Audio 3** medium / small-music / small-sfx ([`stabilityai/stable-audio-3-optimized`](https://huggingface.co/stabilityai/stable-audio-3-optimized), ungated LiteRT/ONNX builds) | [Stability AI Community License](https://stability.ai/license): free for organisations under USD 1M annual revenue, **registration required** ([form](https://stability.ai/community-license)); you own outputs | yes, after registering | **use** (engine 2, the SFX kit) |
| Magenta RealTime ([`google/magenta-realtime`](https://huggingface.co/google/magenta-realtime)) | CC-BY-4.0 | yes, with attribution | possible; streaming/jam model, weaker long-form |
| YuE v1 ([`m-a-p/YuE-s1-7B-anneal-en-cot`](https://huggingface.co/m-a-p/YuE-s1-7B-anneal-en-cot)) | Apache-2.0 | yes | song (lyrics) model; not built for underscore |
| **YuE2** ([`m-a-p/YuE2-3B`](https://huggingface.co/m-a-p/YuE2-3B)) | **CC-BY-NC-4.0** | **no** | excluded |
| DiffRhythm 2 ([`ASLP-lab/DiffRhythm2`](https://huggingface.co/ASLP-lab/DiffRhythm2)) | Apache-2.0 | yes | song model; DiffRhythm-full's card conflicts (Stable Audio licence); not tried |
| MiniMax-Music3 ([`MiniMaxAI/MiniMax-Music3`](https://huggingface.co/MiniMaxAI/MiniMax-Music3)) | no licence field on the repo; a "community licence" is mentioned elsewhere; the Comfy-Org repackage says Apache-2.0 | **unverified** | do not use until the licence file is read |
| SongGeneration (Tencent) | not readable without login | unknown | not used |
| MusicGen ([`facebook/musicgen-large`](https://huggingface.co/facebook/musicgen-large)) | **CC-BY-NC-4.0** | **no** | excluded |
| AudioX | **CC-BY-NC-4.0** | **no** | excluded |
| Demucs htdemucs (stems) | MIT ([repo](https://github.com/facebookresearch/demucs)) | yes | used on the worker |
| audiobox-aesthetics ([`facebook/audiobox-aesthetics`](https://huggingface.co/facebook/audiobox-aesthetics)) | CC-BY-4.0 | internal gate only | used as a judge |
| CLAP ([`laion/larger_clap_music_and_speech`](https://huggingface.co/laion/larger_clap_music_and_speech)) | Apache-2.0 | internal gate only | used as a judge |

The older table in `MEDIA_PROVIDERS_2026.md` §6.5 said the ACE-Step weights repo lacks a LICENSE file. The repo used here declares MIT in its metadata and card. Suno is in active litigation, and Udio cannot export. Neither is usable.

## What the measurements say

**Calibration: one judge, one tense cue** (audiobox-aesthetics, 1–10; CLAP's probability that the clip is "documentary/film score" rather than "stock / muzak / jingle / sung / noisy"):

| source | enjoyment | usefulness | complexity | quality | CLAP film-score p |
|---|---|---|---|---|---|
| synth bed (`music.synth_bed`, what v7 shipped) | **3.3** | 6.2 | **1.9** | 6.6 | 0.02 |
| ACE-Step, `ledger_pulse` | 7.6 | 8.2 | 5.6 | 8.3 | 0.00 |
| ACE-Step, `noir_ledger` | 7.5 | 8.0 | 5.6 | 8.2 | 0.00 |
| ACE-Step, `chamber_story` | 7.5 | 8.1 | 5.6 | 8.1 | 0.00 |
| Stable Audio 3 medium, "staccato strings, cinematic" | 7.4 | 8.0 | 5.3 | 7.9 | **0.59** |

**Adherence: all 63 ACE-Step takes** (3 styles × 7 cues × 3 seeds):
- Tempo within tolerance in 56. Key reads as the brief or its relative in 37; most misses read as the dominant (A for D minor), partly an estimator artefact of harmonic minor.
- Vocal-stem share above 12% in 0.
- 15 takes carried a hard flag: tempo slips on beatless swells, dead air, 4 loop-pasted. Best-of-3 left every cue with a clean pick.

**The "stock music" problem, measured.**
- CLAP labelled 63 of 63 ACE-Step takes, across three palettes, as "generic royalty-free corporate stock music" or "elevator muzak". A different framing does not change it: three caption framings × 3 seeds ("documentary underscore" as now, "cinematic film score, tense thriller", "modern neo-classical, organic recorded instruments") all gave 9/9 "stock".
- Stable Audio 3 on the same three captions behaves the same with a synth-pulse arrangement (one neo-classical take reached 0.28). It reads "film score" only when strings lead the arrangement.
- So CLAP's verdict follows *arrangement* (synth bass + pulse = corporate) more than model quality. It is a weak, biased signal, which is why it is only one term in the take score.
- The underlying point is still true: an ostinato-plus-pulse bed is the sound of production music, and both models default to it.

**Honest quality judgement.**
- **Strengths.** On production quality and usefulness, both open models sit where they should for a bed under narration: clean, full, dark-leaning, nothing harsh, no singing. The fitting makes them feel scored rather than laid in.
- **Weaknesses:**
  - Neither writes a memorable theme: no melodic identity that recurs and develops across the episode.
  - Arrangements default to the explainer-pulse idiom.
  - Spectra are bottom-heavy: sub+low hold about 85% of the energy, presence+air under 4%. This helps the voice but sounds dull on its own.
  - About one take in four is unusable.
- **Bottom line.** It is good library-grade underscore with excellent sync, not distinctive score.

## SFX

- **Procedural designs** (owned outright, deterministic, in key) are better than generated audio for ticks, pops, blips, whooshes, zips, impacts and sub drops. These are short, sharp, transient-defined sounds. SA3 small-sfx rendered them as dense noise.
- **SA3 small-sfx** is good at foley that needs texture: paper slide, page turn, and a riser with an abrupt stop.
  - `scripts/build_sfx_kit.py` builds that kit into `data/sfx_kit/` with licence sidecars, rejecting takes that are flat hiss (2 of 6 rejected).
  - The kit WAVs are gitignored. Rebuild them with the script, after registering for the Stability licence.
- **Libraries reachable from this network** (CC0/CC-BY, commercial OK):
  - archive.org: small. About 44 CC0 items tagged "sound effects" (e.g. qubodup's sfxr set) and 2 CC-BY-4.0; 16 CC0 "cinematic" music items, mostly unusable.
  - Wikimedia Commons: CC0/CC-BY audio, rate-limited.
  - Hugging Face datasets and GitHub.
- **Blocked by the allowlist:** Freesound (the best CC0 source), OpenGameArt, Sonniss GDC bundles, Kenney, Free Music Archive, incompetech, ccMixter, Musopen, Mixkit, Zapsplat. Pixabay audio returns 403.
- **Excluded:** BBC Sound Effects (non-commercial; see `MEDIA_PROVIDERS_2026.md` §6.4).
- If Freesound is allowed, a CC0-only pull through its API into `data/sfx_kit/<kind>/` (with sidecars) is the obvious upgrade for foley.

## Cost

| item | cost |
|---|---|
| ACE-Step take, 20–62 s, with planning LM and stems | 13–18 s of 4090 time, about **$0.004–0.006** |
| one episode's score, 7 cues × best-of-3 | **about $0.09** (measured: 63 takes for three styles cost $0.27) |
| judge (aesthetics + CLAP) per cue | under $0.001 |
| cold worker boot (paid while installing) | 2–8 min, $0.04–0.20 |
| Stable Audio 3 medium on 4 CPUs | free; about 20 s per 30 s of music |
| this investigation (RunPod) | about $2.5–3.6 of worker time, including three crash-loop reboots before the fix below; the account balance fell $3.97 over the window, which includes other agents' spending; under the $6 cap |

For scale, see `MEDIA_PROVIDERS_2026.md` §6.1. Epidemic Pro is $16.99/month on an annual plan, and Artlist Music & SFX Social is $9.99/month. At 8–30 videos a month, our generated score costs $1–3.

## Against Epidemic and Artlist

| | Epidemic / Artlist | this layer (ACE-Step / SA3) |
|---|---|---|
| music itself | human-composed; real themes, arcs, signature sounds; the best tracks are clearly better | competent, clean, generic; no theme |
| fit to the cut | manual editing; Epidemic's MCP can download stems and "recuts" to length | automatic: cue per story section, hits on reveal words at 0 ms, drop-outs on questions, endings on the last frame, key continuity |
| per-video uniqueness | shared library; safelisting needed; claims are possible on unsafelisted channels | unique takes; no third-party Content ID references; licences recorded per cue |
| cost | $10–17/month | about $0.09 per episode |
| licence risk | low while subscribed; lapses affect new uploads only | ACE-Step: low (MIT, stated licensed data). SA3: low once registered, and the licence must be re-checked above USD 1M revenue |

**Recommendation.**
- Keep this layer as the scoring system whichever source wins.
- For now, run `STUDIO_MUSIC_GEN=acestep:<id>+sa3:medium`: a pooled best-of-N across both engines, judged per cue.
- Bias the palettes toward lead strings and organic instruments where the channel allows. That is the one lever that moved CLAP.
- If the owner's ears prefer library music (likely for a flagship channel), add a library provider that feeds Epidemic stems into the same fitter. `fit.render_cue` only needs a take with a tempo grid and, ideally, stems.

## Engineering notes

- **Worker** (`workflows/acestep-music/`): a RunPod serverless endpoint built from a stock `python:3.11-slim` image plus a bootstrap script, so the repo stays the single source. Pod HTTP ports are not reachable from the studio network, which is why it is serverless rather than a pod.
- **The crash that cost the most time.** libsndfile's OGG Vorbis writer segfaults on long buffers. Every cue over about 40 s killed the worker, and RunPod then rebooted it into a full reinstall, with no visible error. The worker now encodes with ffmpeg. It survives a failed preload and reports it through `{"task": "diag"}`, along with log tails. It sends progress updates, so a stalled job shows the stage it died in.
- Results come back inline, so jobs carry one seed each and stems are compressed: a 62 s take with three stems is about 7 MB.

## Reproduce

    # .env: STUDIO_MUSIC_GEN=acestep:<endpoint id>   (or synth | sa3:medium | acestep:<id>+sa3:medium)
    # ACE-Step worker deploy: workflows/acestep-music/README.md
    from studio.score.generate import music_generator
    from studio.score.pipeline import score_episode, remux
    res = score_episode(vo_wav, words, render_plan, sections, out_dir, generator=music_generator(),
                        style="ledger_pulse", script=script_text, kit_root=Path("data/sfx_kit"), video_id="ep01")
    remux(video_mp4, out_dir / "mix.wav", scored_mp4)
    # remix later without re-judging: score_episode(..., reuse={cue_id: take_file_name})

Tests: `tests/test_score_audio.py` (34 tests, offline; model calls are mocked).
