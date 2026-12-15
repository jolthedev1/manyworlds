import json, sys
from pathlib import Path
from concurrent.futures import ProcessPoolExecutor
from studio.art.finish import Finish, finish_file
from studio.parallax import render_parallax
S = Path(sys.argv[1]); PUB = S / "public"; (PUB / "v").mkdir(parents=True, exist_ok=True)
FPS = 30
# (name, start_s, end_s, direction, zoom)  cuts land just before the spoken word
SHOTS = [("airfield", 0.0, 4.1, "right", (1.04, 1.13)),
         ("engines", 4.1, 6.1, "left", (1.10, 1.04)),
         ("furnace", 6.1, 9.45, "right", (1.05, 1.15)),
         ("bankhall", 9.45, 13.35, "left", (1.03, 1.14)),
         ("model", 13.35, 14.8, "right", (1.12, 1.06)),
         ("miles", 14.8, 16.2, "right", (1.04, 1.10)),
         ("scale", 16.2, 21.5, "left", (1.04, 1.16)),
         ("flyingbank", 25.65, 30.6, "right", (1.06, 1.14))]
PAL = ["#E9DFC9", "#22344A", "#D9822B", "#6E8B74", "#1E1E1E"]

def clip(s):
    name, a, b, d, z = s
    fin = S / "fin" / f"{name}.jpg"
    finish_file(S / "raw" / f"{name}.png", fin, Finish(mode="paint", palette=PAL, strength=0.25, texture=0.35))
    out = PUB / "v" / f"{name}.mp4"
    if not out.exists():
        render_parallax(fin, out, seconds=b - a + 0.2, fps=FPS, direction=d, strength=0.03, zoom=z)
    return name

if __name__ == "__main__":
    (S / "fin").mkdir(exist_ok=True)
    with ProcessPoolExecutor(4) as ex:
        print(list(ex.map(clip, SHOTS)))
