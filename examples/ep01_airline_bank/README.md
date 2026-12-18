# Episode 01: The Airline That Became a Bank

The current cut is v8, built by `make_v8.py` (see its docstring for the work directory it needs).

This README describes v7, the 2.5-minute explainer. Its builder, `make.py`, was removed from the tree; it stays
reproducible from git history: `git log --diff-filter=D -- examples/ep01_airline_bank/make.py` names the commit, and
`git show <commit>^:examples/ep01_airline_bank/make.py` restores it. v7 also used plates and posters built by
`examples/hybrid_short_united`, removed in the same commit.

**Story.** In June 2020, United valued its loyalty program at $21.9 billion, using its own 12× EBITDA math. On the same day the stock market valued all of United at about $11.5 billion. United then borrowed $6.8 billion against the program. Delta and American followed, and about $26 billion was lent against frequent flyer programs in under a year.

## How the episode is put together

- **Cuts are anchored to spoken phrases, not to timestamps.** `at("Not a route")` finds the phrase in the word timings.
  - Re-voicing the script (we did this once after critique) re-times the whole edit.
  - Pauses are inserted before reveal lines with `studio.audio.insert_pauses`. Every later cut moves with them.
- **Evidence is the spine.** About 78% of the running time is the filings themselves, charts of filed numbers, real maps and Library of Congress posters.
  - The filings come in through `studio.editorial.filing`:
    - the 8-K and 10-K are rendered as filed, offline;
    - the investor-presentation slides are located by OCR.
  - The quoted words are highlighted as the narrator says them. A misquote raises an error instead of rendering.
- **Generated pictures connect the evidence; they never prove anything.**
  - The stills are Seedream images with the house paint finish.
  - Motion comes from Wan 2.2 TI2V-5B on our own serverless RunPod endpoint, at about $0.06 per 3 s clip.
  - Every frame of every clip was checked before use. Two clips of a card on a desk were rejected because a hand entered the frame; that shot uses the still with depth parallax instead.
- **Sound** is built in `sound()`:
  - a six-act synthesized score whose acts follow the story;
  - drop-outs before the reveal lines;
  - hits, risers and sub-drops placed on cuts;
  - room tone;
  - side-chain ducking;
  - a two-pass loudness master to -14 LUFS / -1 dBTP.
- **Captions** use numerals ("$22 billion"). They come from `script_display.txt` and are timed sentence by sentence against the spoken script.
- **Rights.** `ledger()` writes an entry for every asset before render:
  - filings: fair use, for commentary;
  - posters: public domain, no known restrictions;
  - generated images and narration: marked generated;
  - studio graphics and score: owned.

## Running it

```
PYTHONPATH=. python make.py <work> [--render | --preview]   # v7, restored from history (see above)
```

The work directory needs:
- `vo.wav` and `words.json` (Fish s3-pro at speed 1.15);
- `fin/*.jpg` and `motion/*.mp4`;
- `sec/` (saved filings and slide images from the URLs in `sources.json`);
- `plates/triptych.jpg` and `posters/` (built by `examples/hybrid_short_united`).

`--preview` renders at half resolution for review passes.

## Sources

Every figure maps to a filing in `sources.json`. The full fact base, with what we may and may not say, is in `docs/research/episodes/airline_bank_factbase.md`.

Corrections the fact check forced:
- **The $21.9B was not an appraisal.** It is United's own figure: 12× the program's 2019 EBITDA.
- **The airline's value was about $11.5B, not "about ten".** $11.5B is the market value at the June 12, 2020 close.
- **"People kept swiping" was wrong.** In April–May 2020 cash collections fell about 50%. Net cash flow rose because almost no one was redeeming miles. The script now says that.
