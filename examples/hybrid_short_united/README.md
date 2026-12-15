# Hybrid 41-second short: real archive + one generated style

v31 is v30 ("an airline is a bank that happens to fly") with a real-archive opening. It answers whether we can use real pictures of United the way MagnatesMedia does. We can, within limits:

- **The real pictures:** three United Air Lines travel posters (1945, 1950, 1960) from the Library of Congress. Each carries the rights advisory "No known restrictions on publication. Published without copyright notice", so they are public domain. They are shown unaltered: trimmed to the poster edge and scaled only. Each is mounted as a print on the house paper ground (`studio.editorial.framing.mount_prints`). The ground carries the style; the poster stays what its artist made.
- **The rest:** the eight gouache scenes and the data graphic from v30, unchanged.

Every asset has a rights-ledger entry. `build.py` writes `<work>/ledger.db`, and `sources.json` holds each poster's LOC item, master TIFF and call number.

Run from the repo root:

    PYTHONPATH=. python examples/hybrid_short_united/build.py <work>
    PYTHONPATH=. python examples/hybrid_short_united/plan.py <work> --render

`<work>` holds:
- `raw/*.png` (v30's stills);
- `posters/{yosemite,hawaii,newyork}.jpg` (LOC masters cropped with `sources.json`);
- `vo.wav` and `words.json` (Fish TTS of `script.txt`, $0.007).

## What real photos we can and can't use

- **Public domain (finish or mount freely):**
  - pre-1930 material, and US-published work before 1964 that never renewed or had no notice (LOC flags these);
  - US government work (NARA, DVIDS, NASA).
- **CC BY:** may be altered, with credit; the change is noted in the ledger.
- **CC BY-SA:** may not go through the finish (the derivative would inherit share-alike). It is mounted unaltered instead (`_mount_if_unalterable`), with an on-screen credit. Most modern plane-spotter photos of United aircraft are BY-SA.
- **Not usable:** news-agency photos (AP, Getty, Reuters) and anything without a licence.

Real photos show *a* plane, not *the* moment. Specific 2020 events still need generated illustration or data graphics.
