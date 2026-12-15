# AI-led 30-second short: "an airline is a bank that happens to fly"

A test of a fully generated look: one locked style (Gouache Editorial, IMAGE_CRAFT_STUDY Style B), with no stock or archive footage.

Pipeline (about $0.17 in total):
1. Voice: `script.txt` read by Fish TTS (s3-pro, default voice), with word timestamps.
2. Pictures: 8 stills from Seedream 5.5 through OpenRouter (`shots.json`: style block first, then the subject; $0.02 each).
3. Finish: `paint` finish with a pull toward the five-colour palette, plus paper tooth.
4. Motion: a self-hosted DA3 depth model gives 2.5D parallax camera moves on CPU (`build.py`). Cuts land on the spoken word.
5. Edit (`plan.py`):
   - The comparison graphic draws on the same palette.
   - Two number callouts.
   - Synthesised music bed and three sound effects, ducked under the voice.
   - Captions as a sidecar SRT built from the script's own punctuation.

Run from the repo root with a work dir holding `script.txt` and `shots.json`:

    PYTHONPATH=. python examples/ai_short_miles/build.py <work>      # after generating <work>/raw/*.png and vo.wav
    PYTHONPATH=. python examples/ai_short_miles/plan.py <work> --render

Figures: the June 2020 MileagePlus financing ($6.8B). The $21.9B is United's own valuation (12 × MileagePlus 2019 EBITDA, 8-K of 15 June 2020), not a third-party appraisal; the airline's market value was about $11.5B at the 12 June close. The rendered v30 says "appraisers" and "about ten": both corrected in `script.txt` by the episode fact base (docs/research/episodes/airline_bank_factbase.md). Every picture is an illustration: no liveries, logos or real people.
