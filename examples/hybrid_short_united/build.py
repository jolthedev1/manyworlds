"""v31 pictures: three real 1945-60 United Air Lines posters (Library of Congress, public domain) mounted
unaltered as prints on the house paper ground, then the eight generated gouache scenes from v30 with the
paint finish and depth parallax. Writes <work>/v/*.mp4 and the rights ledger <work>/ledger.db.

    PYTHONPATH=. python examples/hybrid_short_united/build.py <work>
<work> holds raw/*.png (v30's Seedream stills) and posters/{yosemite,hawaii,newyork}.jpg (LOC masters,
converted to JPEG and trimmed with sources.json's crops: scanner bed and colour targets off).
"""
import hashlib, json, sys
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import numpy as np

from studio.art.finish import Finish, finish_file
from studio.editorial.framing import mount_print, mount_prints
from studio.db import connect
from studio.ledger import RightsLedger
from studio.parallax import render_parallax
from studio.schemas.ledger import LedgerEntry, LicenseType

S = Path(sys.argv[1]); HERE = Path(__file__).parent
SRC = json.loads((HERE / "sources.json").read_text())
GROUND, INK = "#E9DFC9", "#22344A"
FIN = Finish(mode="paint", palette=["#E9DFC9", "#22344A", "#D9822B", "#6E8B74", "#1E1E1E"], strength=0.25, texture=0.35)
# (name, start, end) in seconds on the v31 narration; prints get a slow push only (a flat print has no depth)
PRINTS = [("triptych", 0.0, 4.9), ("yosemite", 4.9, 5.95), ("hawaii", 5.95, 7.0), ("newyork", 7.0, 8.35)]
SCENES = [("airfield", 8.35, 12.85, "right"), ("engines", 12.85, 14.7, "left"), ("furnace", 14.7, 18.65, "right"),
          ("bankhall", 18.65, 22.85, "left"), ("model", 22.85, 24.3, "right"), ("miles", 24.3, 25.7, "left"),
          ("scale", 25.7, 31.3, "right"), ("flyingbank", 35.7, 41.0, "left")]


def _print(job):
    name, a, b = job
    plate = S / "plates" / f"{name}.jpg"
    order = ["yosemite", "hawaii", "newyork"]
    if name == "triptych":
        mount_prints([S / "posters" / f"{k}.jpg" for k in order], plate, ground=GROUND, ink=INK)
    else:
        mount_print(S / "posters" / f"{name}.jpg", plate, ground=GROUND, ink=INK)
    flat = np.ones((1080, 1920), np.float32)
    zoom = (1.0, 1.05) if name == "triptych" else (1.02, 1.07)
    return render_parallax(plate, S / "v" / f"{name}.mp4", seconds=b - a + 0.2, fps=30, direction="right",
                           strength=0.0, zoom=zoom, depth=flat)


def _scene(job):
    name, a, b, d = job
    fin = finish_file(S / "raw" / f"{name}.png", S / "fin" / f"{name}.jpg", FIN)
    return render_parallax(fin, S / "v" / f"{name}.mp4", seconds=b - a + 0.2, fps=30, direction=d, strength=0.03,
                           zoom=(1.04, 1.10))


def ledger():
    conn = connect(S / "ledger.db")
    led = RightsLedger(conn)
    sha = lambda p: hashlib.sha256(Path(p).read_bytes()).hexdigest()
    for k, meta in SRC["posters"].items():
        led.add(LedgerEntry(
            id=f"v31-{k}", video_id="v31", beat_id=k, asset_uri=str(S / "posters" / f"{k}.jpg"),
            source_url=meta["loc_item"], source_name="Library of Congress, Prints & Photographs Division",
            license_type=LicenseType.public_domain, license_detail="No known restrictions on publication. "
            "Published without copyright notice.", attribution_text=f"{meta['title']} ({meta['date']}). Library of Congress",
            verified=True, provider="loc", provider_asset_id=meta["call_number"], creator=meta.get("creator"),
            restrictions=["trademark: United Air Lines name and marks shown in editorial context only"],
            content_sha256=sha(S / "posters" / f"{k}.jpg"),
            notes="shown unaltered (trimmed to the poster edge, scaled) as a mounted print"))
    for name, *_ in SCENES:
        led.add(LedgerEntry(id=f"v31-{name}", video_id="v31", beat_id=name, asset_uri=str(S / "raw" / f"{name}.png"),
                            source_name="studio", license_type=LicenseType.generated,
                            license_detail="Seedream 5.5 via OpenRouter; illustrative, no real people or brands",
                            content_sha256=sha(S / "raw" / f"{name}.png"), notes="modified: paint finish"))
    conn.commit()
    return led


if __name__ == "__main__":
    for d in ("v", "fin", "plates"):
        (S / d).mkdir(exist_ok=True)
    ledger()
    with ProcessPoolExecutor(4) as ex:
        for out in list(ex.map(_print, PRINTS)) + list(ex.map(_scene, SCENES)):
            print(out)
