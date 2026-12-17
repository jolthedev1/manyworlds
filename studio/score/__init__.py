"""The audio layer that makes a cut feel produced: a score that follows the story, sound design on the
picture's events, and a mix mastered for YouTube.

- `cues`      cue sheet from the story (sections, reveal moments from words.json, the render plan)
- `generate`  music providers (ACE-Step 1.5 on RunPod, Stable Audio 3 on CPU, synth), env-swappable
- `fit`       fit a generated take to its cue (downbeat cut/loop, intensity by stems or gain)
- `sfx`       sound-effect kit (procedural numpy designs, Stable Audio 3 SFX, CC0 files)
- `place`     SFX placer: reads the render plan (cuts, count-ups, documents, reveals)
- `mix`       music under the voice (look-ahead ducking, mid-band carve), hits, master to -14 LUFS / -1.5 dBTP
- `qc`        listening proxies: loudness, spectrum, tempo/key, dynamics, repetition, beat alignment
- `loudness`  BS.1770 loudness, true peak, limiter
"""
