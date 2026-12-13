"""biz-0001 v3 beats: the v2 edit, with a planned source class and a one-line reason per beat.
Real-world things -> real_broll (the sourcing agent finds them); scenes no camera captured ->
ai_still; hero beats (cold open, the reveal, an act break) -> ai_video; data -> graphic/evidence.
Run from the repo root: python fixtures/airlines_v3/make_beats.py"""

import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
v2 = json.loads((HERE.parent / "airlines_v2" / "beats.json").read_text())
B, acts = v2["beats"], v2["acts"]

PLAN = {
    "c01": ("ai_video", "cold open hero: slow drift over the storage field sets the mood"),
    "c02": ("real_broll", "real place: aircraft storage in the desert"),
    "c03": ("real_broll", "real place: an empty terminal"),
    "c04": ("real_broll", "real place: financial district at night"),
    "c05": ("evidence", "the term sheet's collateral line is the question of the video"),
    "s01": ("real_broll", "real object: hangar"), "s02": ("real_broll", "real object: engine"),
    "s03": ("real_broll", "real place: runway lights"), "s04": ("real_broll", "real object: covered engine"),
    "s05": ("ai_still", "metaphor ('runs out of runway'): no camera captured it"),
    "m01": ("real_broll", "real object: a boarding pass in hand"),
    "m02": ("ai_video", "act break hero: the pass dissolving is a concept, animated"),
    "m03": ("evidence", "the deal made the papers: headline recreation"),
    "r01": ("ai_video", "the reveal: hero shot of a loyalty card, no real brand"),
    "r02": ("ai_still", "concept: a card with the appraisal number"),
    "r03": ("evidence", "share price: ticker"),
    "e01": ("real_broll", "real place: busy gate"), "e02": ("real_broll", "real object: card terminal"),
    "e03": ("real_broll", "real object: phone wallet"), "e04": ("real_broll", "real place: departures hall"),
    "e05": ("ai_still", "concept: miles turned into money"),
    "e06": ("real_broll", "real action: card tapped on a reader"),
    "e07a": ("real_broll", "real place: an airport apron at night"),
    "e07": ("evidence", "the claim, as a wire card"),
    "p01": ("ai_still", "a cockpit approach in a storm: unsafe to film, stylised"),
    "p02": ("real_broll", "real action: refuelling"),
    "p03a": ("ai_still", "concept: weightless promise"),
    "p03": ("graphic", "the money flow, drawn"),
    "p04": ("real_broll", "real place: parked jets at dawn"),
    "x01": ("real_broll", "real place: boarding a cabin"),
    "x02": ("ai_still", "concept: a cabin that is a bank"),
}
for b in B:
    cls, why = PLAN[b["id"]]
    b["source_class"], b["source_reason"] = cls, why
    t = {"real_broll": "stock", "ai_still": "ai_still", "ai_video": "ai_i2v"}.get(cls)
    if t:
        b["shot"]["type"] = t
        b["shot"].pop("fallback", None)
json.dump({"acts": acts, "beats": B}, open(sys.argv[1] if len(sys.argv) > 1 else HERE / "beats.json", "w"), indent=1)
print(len(B), "beats")
