# Narrator voice: bake-off and pick (December 2026)

**Pick: Fish Audio `s3-pro` with a voice designed for the channel ("MW Narrator v1"), speed 1.05.**
It beat every open-weight model and Fish's own newer `drama-3` in a blind audio-LLM panel, gives exact word
timestamps with the audio (captions need no extra aligner), costs about **$0.014 per finished minute**
(~$0.17 for a 12-minute episode), and is already wired in (`STUDIO_TTS=fish`). The best open-weight model,
**Qwen3-TTS 1.7B Base (Apache-2.0)** cloning the same voice, came second and is the fallback if we ever want
to leave Fish.

The narration problem was mostly not the model. Production sent no voice id, so Fish picked **a different
voice on every call**: shipped videos changed narrator between sections. It also ran at speed 1.15. Both are
fixed: the provider now refuses to run without a narrator voice, and the voice, model and speed come from
`.env` (below).

## What was tested

Same 135-word passage for every candidate: the ep01 cold open plus the numbers-dense "swipe" section
(`examples/ep01_airline_bank/script_lab/final.txt`). Every cloning model got the same 20 s reference clip of
the designed voice, so the comparison is about the model, not the timbre.

- **Listen-proxy metrics.** faster-whisper large-v3 word error rate (WER), pitch variation (pyin), the share of
  punctuation boundaries with a pause, the speaking rate, and the lowest ASR word probability, which
  catches glitches.
- **Blind pairwise panel.** Audio-in LLMs on OpenRouter, clips unlabelled, every pair played in both orders. A
  round robin with Gemini 3.8 Flash over 7 finalists, then Gemini 4 Carbon on the top three. Only pairs with
  the same winner in both orders count as signal: Flash showed clear position bias, splitting 11 of 21 pairs by
  order.
- **Delivery-control probes.** `[emphasis]`, `[pause]`, `[long pause]`, an ellipsis and the speed setting,
  each measured from the timestamps.

The samples, metrics, panel transcripts and cost log were kept outside the repo. The owner's listening copies
are in `out/voice_bakeoff/` (gitignored):

1. `1_PICK_...`: the pick.
2. `2_open_weight_...`: the Qwen3-TTS runner-up.
3. `3_vibevoice...`: VibeVoice-1.5B, ranked third.
4. `0_CURRENT_baseline...`: what we shipped until now.
5. `4_pick_through_pipeline...`: the pick through `run_voice`, with a beat, one emphasis and a slower line.

### Results

| Rank | Candidate | Licence (weights) | Panel | Metrics and notes |
|---|---|---|---|---|
| 1 | **Fish s3-pro + designed voice, speed 1.05** | API, paid plan: commercial use allowed ([terms](https://fish.audio/terms)) | Gemini 4 Carbon picked it over Qwen (twice: at speed 1.0 and at the shipping 1.05) and over VibeVoice, in both orders, "clear" margins | 151 wpm, WER at the floor, pauses at 86% of punctuation. The judge said it "lets pauses land between ideas", "gives numbers proper weight" and has "downward inflections on the punchlines". |
| 2 | Qwen3-TTS-12Hz-1.7B-Base, voice clone | Apache-2.0 ([card](https://huggingface.co/Qwen/Qwen3-TTS-12Hz-1.7B-Base), [repo](https://github.com/QwenLM/Qwen3-TTS)) | Flash: 10 of 12 votes. Carbon: lost to Fish twice | 158 wpm, clean. Weak spot: a rising, list-like intonation on reveals ("The frequent flyer program?"), and sentences run together. No word timestamps (needs an aligner). |
| 3 | VibeVoice-1.5B, voice clone | MIT, but the card says research only, "not recommended" for commercial use ([card](https://huggingface.co/microsoft/VibeVoice-1.5B)) | 8 of 12 votes. Lost to both above in the Carbon round | Lively, but it adds whooshes and sub-drops nobody asked for (a known quirk). Not shippable. |
| 4 | VoxCPM1.5, voice clone | Apache-2.0 ([card](https://huggingface.co/openbmb/VoxCPM1.5)) | 6 of 12 votes | Very clean audio, flatter delivery, one 3 s dead-air gap. |
| 5 | Qwen3-TTS CustomVoice "Ryan" + style instruction | Apache-2.0 | 4 of 12 votes | Best single rating (7/10) on one take, but reruns scored 4/10: unstable. |
| 6 | Fish `drama-3` + designed voice | API. Its open weights top the [open-weights leaderboard](https://artificialanalysis.ai/text-to-speech/leaderboard/provider-voice/open-weights) but carry a research licence | 3 of 12 votes. Lost to s3-pro in both orders | 127 wpm (too slow) and runs sentences together. About 3x the price. With inline tags it **switched to another voice mid-paragraph**. |
| 7 | **Current production** (s3-pro, no voice id, speed 1.15) | API | 3 of 12 votes. Lost to the pick decisively in both orders | The voice changes between paragraphs. |
| - | Chatterbox Turbo / Chatterbox | MIT ([turbo](https://huggingface.co/ResembleAI/chatterbox-turbo), [base](https://huggingface.co/ResembleAI/chatterbox)). Retired by Resemble in Aug 2026. Outputs are watermarked (PerTh) | Single ratings 2/10 and 4/10 | Turbo repeated a word ("swipe. swipe"). Robotic cadence. |
| - | Kokoro-82M (am_michael, am_fenrir) | Apache-2.0 ([card](https://huggingface.co/hexgrad/Kokoro-82M)) | 4/10 | Clean but metronomic: pauses at only 40% of punctuation. Fixed voices, no cloning. |

**Excluded on licence, not run:**

- Spark-TTS: CC-BY-NC-SA-4.0 ([card](https://huggingface.co/SparkAudio/Spark-TTS-0.5B)).
- Higgs Audio v2: Boson community licence, which needs an expanded licence above 100k annual users
  ([discussion](https://huggingface.co/bosonai/higgs-audio-v2-tokenizer/discussions/8)).
- Higgs v3: research and non-commercial only ([card](https://huggingface.co/bosonai/higgs-audio-v3-tts-4b)).
- Fish open weights: research licence.
- Breeze TTS 2 and Voxtral TTS: non-commercial.

**Not run, licence OK:**

- Dia-1.6B ([Apache](https://huggingface.co/nari-labs/Dia-1.6B)) and Sesame CSM-1B
  ([Apache](https://huggingface.co/sesame/csm-1b)): dialogue models.
- Orpheus 3B ([card](https://huggingface.co/canopylabs/orpheus-3b-0.1-ft)): tagged Apache, but it is a
  Llama 3.2 fine-tune, so the Llama licence applies too.
- Maya1 ([Apache](https://huggingface.co/maya-research/maya1)), Zonos
  ([Apache](https://huggingface.co/Zyphra/Zonos-v0.1-transformer)) and NeuTTS Air
  ([Apache](https://huggingface.co/neuphonic/neutts-air)): out of time.
- Kyutai TTS 1.6B ([CC-BY-4.0](https://huggingface.co/kyutai/tts-1.6b-en_fr)): returns word timestamps
  natively, worth a look for an open stack.
- IndexTTS-2 ([card](https://huggingface.co/IndexTeam/IndexTTS-2)): no licence tag on the card, custom
  licence, commercial terms unclear.

### Findings that change how we direct the voice

- **Always send a voice.** Without `reference_id`, Fish picks a voice per request.
- **Less markup reads better.** Heavy `[pause]`/`[emphasis]` markup on most sentences scored lowest of the
  designed-voice Fish reads (3/10, "pauses mechanically tied to punctuation"). An acting tag on every line
  versus none was a 1-1 split, so per-line tags neither help nor hurt on s3-pro.
- **Tags can do damage on `drama-3`.** There they swapped the speaker. Keep `drama-3` out of production until
  that is understood.
- **Fish timestamps come from the text, not the audio.** They list every word even if the model garbled one.
  Whisper is no perfect check either: it skipped a line that was clearly spoken.
- **Measured effect of Fish markup** (timestamps at 80 ms resolution; tags are never spoken and never appear
  in the timestamps):
  - `[emphasis] twelve` holds the word 0.72 s instead of 0.64 s.
  - `[pause]` puts 0.40 s where there was no gap.
  - `[long pause]` gives 0.88 s instead of 0.40 s.
  - An ellipsis gives only 0.16 s.
  - Speed 0.9 and 1.1 scale as expected.

## Configuration

```
STUDIO_TTS=fish
FISH_API_KEY=...            # proxy-injected in the cloud sessions
FISH_VOICE_ID=<private voice id of "MW Narrator v1 (designed)" on the channel's Fish account>
FISH_MODEL=s3-pro
FISH_SPEED=1.05
```

- `FISH_VOICE_ID` is used when the bible or script `voice_id` is empty or still a `REPLACE_...` placeholder. A
  real `voice_id` in the bible wins.
- With neither set, synthesis raises `ProviderNotConfigured`. `FISH_ALLOW_RANDOM_VOICE=1` allows Fish's
  random voice, for throwaway drafts only.
- `python -m studio.doctor` reports the narrator voice.

**Making or replacing the narrator voice** (free, about a minute):

1. `POST https://api.fish.audio/v1/voice-design` with header `model: voice-design-1` and body
   `{"instruction": <brief, up to 2000 chars>, "reference_text": <a line of the script, up to 300 chars>,
   "language": "en", "n": 4}`. The response holds four `candidates[].audio_base64` WAVs.
2. Pick one by ear.
3. Save it as a private voice: `FishAudio().voices.create(title=..., voices=[wav_bytes], texts=[line],
   visibility="private")`. Its `id` is the new `FISH_VOICE_ID`.

The brief used for MW Narrator v1 asked for:

> A warm, intelligent American male narrator in his late thirties for a premium business-history
> documentary channel. Conversational and quietly confident, like a smart friend telling you a fascinating
> story over coffee: relaxed baritone, natural rhythm, slight wry amusement on the ironic lines, clear diction
> on numbers, no announcer voice, no movie-trailer drama, no breathiness. Studio-clean close-mic recording,
> medium pace.

A designed voice is nobody's likeness. Community voices in Fish's library are user uploads with unclear
consent: avoid them for a monetized channel.

## Delivery controls (for the script engine)

Since v1.9, `DirectedLine` carries these fields. The voice director (`studio/agents/creative.py`) can now set
them, and `run_voice` applies them with any provider.

| Field | Effect | Fish | Providers without native support |
|---|---|---|---|
| `pause_after` (s) | Exact silence after the line (unchanged) | Inserted at the gap between lines, found from the timestamps | Same |
| `beats: [word]` | A held breath inside the line, after that word (at least `BEAT_S` = 0.35 s) | `word [pause]` in the text, then the gap is made exact from the timestamps | Exact silence spliced at the word gap |
| `emphasis: [word]` | Stress one word (`run_voice` sends at most 1 per line) | `[emphasis] word` | Ignored |
| `pace` (0.8-1.25) | Speaking rate for the line, relative to normal | The section is split into runs of equal pace; each run is one call with `speed = FISH_SPEED x pace` | The unit is time-stretched with ffmpeg `atempo` (pitch kept); timings scaled |
| `direction` / section `delivery` | Plain-language acting tag (unchanged) | `[tag]` inline | Passed as `direction` |

Use them rarely: a few beats and pace changes per video, on the reveals. The panel heard dense markup as
mechanical. Provider capabilities are flags on `TTSProvider` (`supports_pace`, `supports_marks`, plus
`mark()`), and `CachedTTS` keys the cache on the rate, so changing the speed never replays old audio. Tests:
`tests/test_voice_delivery.py`.

## Cost per finished minute (~150 wpm)

| Option | Per minute | 12-min episode | Notes |
|---|---|---|---|
| **Fish s3-pro (pick)** | ~$0.014 | ~$0.17 | $15 per M UTF-8 bytes (measured against the credit balance). Word timestamps included. |
| Fish drama-3 | ~$0.05 | ~$0.55 | $50 per M characters after the launch discount ended (Nov 2026) |
| Qwen3-TTS 1.7B on RunPod serverless | ~$0.02-0.03 GPU | ~$0.3-0.5 | Faster than real time on a 48-96 GB card. Each cold start installs the package and downloads weights (~2-3 min) unless an image is baked. Word timings need forced alignment (WhisperX path in `studio/align.py`, or torchaudio MMS_FA). |
| ElevenLabs (not signed up) | ~$0.08-0.16 | ~$1-2 | API list prices per 1k characters vary by model; published figures conflict ([pricing](https://elevenlabs.io/pricing/api)). Creator plan $22/month. Commercial rights from the Starter plan up. |

## Owner options

1. **Keep the pick** (recommended). Set the three `.env` lines above and listen to
   `out/voice_bakeoff/1_PICK_...`. If the timbre is wrong, run voice design again with a different brief:
   it is free and takes a minute.
2. **Open-weight fallback: Qwen3-TTS Base** cloning the same reference clip, on our RunPod. It is Apache-2.0
   with no vendor lock and is the runner-up on quality. It costs a persistent serverless endpoint (a baked
   image is best) and an aligner for captions. The bake-off scripts show the exact calls: `create_voice_clone_prompt`
   once, then `generate_voice_clone` per section.
3. **ElevenLabs** (v3/v4 voices with audio tags) if the owner wants a paid A/B against Fish. Budget ~$1-2 per
   episode. Not tested: no account was opened.
4. **A human voice.** Record 1-3 minutes of a real narrator (with written consent) and save it as the Fish
   voice. The pipeline does not change.

The judges are a proxy, not ears. The panel only ranks, and its position bias is real. The owner's listen
decides.
