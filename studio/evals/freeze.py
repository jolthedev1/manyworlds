"""Build the frozen inputs under fixtures/evals/ (run rarely, on purpose, and commit the result with a reason).

    python -m studio.evals freeze script|plan|diagram|sourcing [--slice-video V --slice-plan P --slice-sidecars DIR]

Sources: the committed examples (ep01 script lab, ep02 story engine run, the diagrams), the gold set as the judges
see it, and, for the plan slice and the sourcing recording, local artefacts that are not in git (the v9.1 slice render
and plan, the HTTP cache, the hand-picked manifest). Nothing copied here may hold a picture we did not make: the slice
samples are redacted (studio.evals.plan.redact) and the sourcing recording is metadata only.
"""
from __future__ import annotations

import json
import re
import shutil
from dataclasses import asdict
from pathlib import Path

from .core import FIXTURES, ROOT

EX = ROOT / "examples"


# ------------------------------------------------------------------------------------------ script

def freeze_script() -> list[Path]:
    from ..story.judging import gold_set
    d = FIXTURES / "script"
    c = d / "champion_ep02"
    c.mkdir(parents=True, exist_ok=True)
    s4, lab = EX / "ep02_aairpass" / "story_v4", EX / "ep02_aairpass" / "script_lab"
    out = []
    for src, name in ((s4 / "directed_script.json", "directed_script.json"), (s4 / "architecture.json", "architecture.json"),
                      (lab / "facts.md", "facts.md"), (lab / "facts_verified.md", "facts_verified.md"),
                      (lab / "script_fixes.md", "script_fixes.md"), (s4 / "final.txt", "final.txt")):
        shutil.copyfile(src, c / name)
        out.append(c / name)
    (c / "meta.json").write_text(json.dumps({"story_id": "ep02", "title": "AAirpass", "source": "examples/ep02_aairpass/story_v4"},
                                            indent=1) + "\n")
    g = d / "gold_pairs.jsonl"
    g.write_text("".join(json.dumps({"id": p.id, "mode": p.mode, "good": p.good, "bad": p.bad}) + "\n" for p in gold_set()))
    return out + [c / "meta.json", g]


# ------------------------------------------------------------------------------------------ plan

# The synthetic library of tests/test_shot_planner.py: descriptions only, no files (planning reads text).
PHOTOS = [
    ("p_parked", "United Airlines planes parked at the airport during the 2020 pandemic", 2020),
    ("p_goldman", "Goldman Sachs headquarters building in New York", 2024),
    ("p_chase", "Chase bank branch, credit card signage", 2020),
    ("p_checkin", "empty airline check-in counters in 2020", 2020),
    ("p_kiosk", "self-service kiosks, travellers redeem miles for a seat", 2018),
    ("p_787", "United Boeing 787 taxiing", 2026),
    ("p_787b", "United Boeing 787 on approach", 2019),
    ("p_cayman", "Georgetown harbour, Cayman Islands company registry", 2011),
    ("p_cabin", "an empty flight cabin, seats", 2020),
    ("p_stored", "airliners stored in the desert", 2026),
    ("p_dc10", "United DC-10 jet at the gate", 1980),
    ("p_727", "a frequent flyer boards a 727", 2010),
    ("p_mail", "airmail plane, the first United flights", 1918),
    ("p_currency", "printing currency notes, a bank", 1929),
    ("p_poster", "airline travel poster, Hawaii trip", 1949),
    ("p_lenders", "bankers sign a loan, lenders at a table", 2019),
    ("p_points", "a traveller checks miles balance on a phone", 2022),
    ("p_ord", "United planes at Chicago O'Hare", 2020),
    ("p_seat", "award seat on a plane, passengers", 2021),
    ("p_board", "departures board, flights cancelled", 2020),
]
VIDEOS = [("v_takeoff", "United 737 takeoff, airline flying"), ("v_loading", "cargo loading a United 777"),
          ("v_board", "split-flap departures board, flights"), ("v_1956", "1956 film of an airport, airliners")]
PLATES = (("till", "a cash till, money"), ("pawnshop", "a pawnshop counter, a pledged ticket"),
          ("asleep", "a man asleep at night, the clock"), ("signing", "a pen signing a loan"))


def synthetic_words(final: str) -> list[list]:
    """Even word timings (0.33 s a word, pauses at sentence and paragraph ends): a stand-in for the TTS alignment."""
    from ..planner.inputs import tokens
    out, t = [], 0.3
    for para in [p for p in final.strip().split("\n\n") if p.strip()]:
        for tok in tokens(para):
            out.append([tok, round(t, 3), round(t + 0.27, 3)])
            t += 0.33 + (0.35 if re.search(r"[.?!]$", tok) else 0.0)
        t += 0.6
    return out


def freeze_planner() -> list[Path]:
    d = FIXTURES / "plan" / "planner_ep01"
    d.mkdir(parents=True, exist_ok=True)
    lab = EX / "ep01_airline_bank" / "script_lab_v3"
    out = []
    for name in ("final.txt", "final_display.txt", "beats.md", "facts.md"):
        shutil.copyfile(lab / name, d / name)
        out.append(d / name)
    shutil.copyfile(EX / "ep01_airline_bank" / "sources.json", d / "sources.json")
    (d / "words.json").write_text(json.dumps(synthetic_words((lab / "final.txt").read_text())))
    assets = [{"id": a, "kind": "photo", "file": f"{a}.jpg", "text": t, "credit": "Test, CC BY", "year": y,
               "width": 1920, "height": 1080, "archive": y < 1975} for a, t, y in PHOTOS]
    assets.append({"id": "exec_kirby", "kind": "portrait", "file": "k.jpg", "text": "Scott Kirby portrait", "credit": "Test",
                   "year": 2018, "people": ["Scott Kirby"], "width": 960, "height": 1200})
    assets += [{"id": v, "kind": "video", "file": f"{v}.mp4", "text": t, "credit": "Test, CC BY", "duration": 45.0,
                "windows": [[1.0, 7.0], [12.0, 7.0], [23.0, 7.0], [34.0, 7.0]]} for v, t in VIDEOS]
    assets += [{"id": f"plate:{n}", "kind": "plate", "file": f"{n}.jpg", "text": f"{n} {s}", "credit": "Illustration"}
               for n, s in PLATES]
    (d / "assets.json").write_text(json.dumps(assets, indent=1) + "\n")
    (d / "meta.json").write_text(json.dumps({"video_id": "eval_ep01", "title": "The Day United Pawned Its Frequent Flyers",
                                             "diagram": "money_pipe", "source": "examples/ep01_airline_bank/script_lab_v3"},
                                            indent=1) + "\n")
    return out + [d / "sources.json", d / "words.json", d / "assets.json", d / "meta.json"]


def freeze_slice(video: Path, plan: Path, public: Path | None, reference: Path | None = None) -> list[Path]:
    """`plan`: the v9.1 render plan already cut to the slice (or a full plan: it is cut here). `public`: its public
    dir (clip sidecars). `video`: the slice render."""
    from ..editorial.cut_qc import load_sidecars
    from ..editorial.pixel_qc import sample_cut
    from ..editorial.variety import load_rules
    from .plan import SLICE, pack_pixels, slice_plan
    d = FIXTURES / "plan" / "slice_v91"
    d.mkdir(parents=True, exist_ok=True)
    p = json.loads(Path(plan).read_text())
    if p["duration_frames"] > (SLICE[1] - SLICE[0]) * p["fps"] + 1:
        p = slice_plan(p, *SLICE)
    side = load_sidecars(p["beats"], public)
    (d / "plan.json").write_text(json.dumps(p, indent=1) + "\n")
    (d / "sidecars.json").write_text(json.dumps(side, indent=1) + "\n")
    P = load_rules()["pixels"]
    smp = sample_cut(Path(video), P["sample_fps"], tuple(P["sample_size"]))
    (d / "pixels.npz.xz").write_bytes(pack_pixels(smp.frames, p, smp.fps))
    meta = {"slice_s": list(SLICE), "sample_fps": P["sample_fps"], "sample_size": P["sample_size"],
            "redaction": "beats with third-party media: 9x16 mean-colour mosaic; coded frames quantised to steps of 8"}
    if reference and Path(reference).exists():
        meta["full_picture_reference"] = {k: v.get("stats") for k, v in json.loads(Path(reference).read_text()).items()}
    (d / "meta.json").write_text(json.dumps(meta, indent=1) + "\n")
    return [d / "plan.json", d / "sidecars.json", d / "pixels.npz.xz", d / "meta.json"]


# ------------------------------------------------------------------------------------------ diagram

def freeze_diagram() -> list[Path]:
    from ..diagrams import beat_figures
    d = FIXTURES / "diagram"
    d.mkdir(parents=True, exist_ok=True)
    out = []
    for src in (EX / "ep02_aairpass" / "forever_scale.diagram.json", EX / "ep02_aairpass" / "forever_scale.story.json",
                EX / "ep01_airline_bank" / "money_pipe_subset.diagram.json"):
        shutil.copyfile(src, d / src.name)
        out.append(d / src.name)
    figs = beat_figures((EX / "ep02_aairpass" / "script_lab" / "beats.md").read_text())
    (d / "ep02_figures.json").write_text(json.dumps(figs, indent=1) + "\n")
    return out + [d / "ep02_figures.json"]


# ------------------------------------------------------------------------------------------ sourcing

def freeze_sourcing(hand_manifest: Path | None = None, http_cache: Path | None = None) -> list[Path]:
    from ..sourcing.real_library import load_needs, parse_visuals
    from .sourcing import DIR, record
    DIR.mkdir(parents=True, exist_ok=True)
    needs, other = parse_visuals((EX / "ep02_aairpass" / "script_lab" / "visuals.md").read_text())
    needs = load_needs(EX / "ep02_aairpass" / "real_needs.yaml", needs)
    rows = []
    for n in needs:
        r = asdict(n)
        r["pins"] = []   # an acceptance run ignores the pins (they are the reference)
        rows.append(r)
    (DIR / "needs.json").write_text(json.dumps({"needs": rows, "other": other}, indent=1) + "\n")
    hand = json.loads(Path(hand_manifest or ROOT / "data" / "ep02_real" / "manifest.json").read_text())
    ref = {"files": [f"{r['provider']}:{r['provider_id']}" for r in hand], "needs": sorted({r["need"] for r in hand}),
           "source": "data/ep02_real/manifest.json (the hand pull; not in git)"}
    (DIR / "reference.json").write_text(json.dumps(ref, indent=1) + "\n")
    info = record(http_cache=http_cache)
    print(f"recorded: {info}")
    return [DIR / "needs.json", DIR / "reference.json", DIR / "recording.json.xz"]
