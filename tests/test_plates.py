"""The plates stage (studio/plates): illustration plates where real pictures are missing, wired into `studio run`.

No network: every test runs with sockets blocked. The stub provider draws local stand-ins; a fake paid provider
checks the cap, the run-ledger rows and the cache (a rerun never pays twice)."""
from __future__ import annotations

import json
import socket
from pathlib import Path

import numpy as np
import pytest
from PIL import Image

from studio.plates import scenes as S
from studio.plates.stage import PlatesOut, run_plates, settings, with_plates
from studio.providers.base import GeneratedMedia
from studio.run.contracts import Artifact, SourcingOut, StoryOut
from studio.run.stage import StageContext
from studio.schemas.shotlist import Generation
from studio.script_engine.runtime import StageLedger


@pytest.fixture(autouse=True)
def no_network(monkeypatch):
    def refuse(*a, **k):
        raise OSError("network blocked in tests")
    monkeypatch.setattr(socket.socket, "connect", refuse)
    monkeypatch.setattr(socket, "create_connection", refuse)
    for k in ("STUDIO_PLATES", "STUDIO_PLATES_USD", "STUDIO_GENERATED_DB"):
        monkeypatch.delenv(k, raising=False)


ARCH = {
    "characters": [{"name": "Anthony DeAngelis", "aliases": ["DeAngelis"], "role": "antagonist"},
                   {"name": "Ira Haupt & Co.", "aliases": ["Haupt"], "role": "supporting"}],
    "set_pieces": [{"id": "SP1", "where": "Bayonne tank farm", "when": "A Friday in 1963", "who": ["Investigators"],
                    "object": "The weekly inventory sheet", "turn": "The count has no system behind it",
                    "visual": "Tanks linked by pipes; a Friday calendar page; the sheet stamped", "facts": ["F1"]},
                   {"id": "SP2", "where": "New York", "when": "1963", "who": ["Haupt"], "object": "Receipts",
                    "visual": "Haupt hands a stack of '$136,000,000' receipts to a banker", "facts": ["F2"]}],
    "visual": {"metaphor_family": "passing a parcel",
               "metaphors": [{"idea": "a receipt travels further than the oil",
                              "image": "A parcel passed down a line while its contents stay in the first room"}],
               "gags": ["Narration: 'every week.' Picture: a calendar with six blank days and one Friday."]},
    "sequences": [{"id": "Q1", "scenes": [{"where": "Bayonne", "who": ["DeAngelis"],
                                           "action": "DeAngelis shows an inspector the full tanks"}]},
                  {"id": "Q2", "scenes": [{"where": "Not specified", "who": [], "action": "A portrait of DeAngelis"}]}],
    "ending_image": "A single stamped receipt drifting across an empty tank farm at dusk.",
}


def directed() -> dict:
    lines = [("P01", "Q1", "On Fridays in Bayonne, a custodian counted the oil in the tanks.", ["F1"]),
             ("P01", "Q1", "He had no system for checking that count.", []),
             ("P02", "Q1", "Anthony DeAngelis ran Allied Crude from a desk beside the tanks.", []),
             ("P03", "Q2", "Then Haupt passed the warehouse receipts on to banks.", ["F2"]),
             ("P04", "Q2", "What were the receipts worth?", []),
             ("P05", "Q2", "The oil that remained sold for a fraction of the paper.", [])]
    out, t = [], 0.0
    for k, (p, q, vo, facts) in enumerate(lines):
        out.append({"id": f"{p}.s{k}", "beat": p, "sequence": q, "vo": vo, "t_start": t, "t_end": t + 20.0,
                    "facts": facts})
        t += 20.0
    return {"title": "Salad", "characters": ["Anthony DeAngelis", "Ira Haupt & Co."], "sentences": out,
            "metaphor_family": "passing a parcel"}


@pytest.fixture
def run(tmp_path):
    """A run dir with a v4 story (directed script + architecture) and a sourcing result: one real pick."""
    story = tmp_path / "story"
    story.mkdir()
    (story / "directed_script.json").write_text(json.dumps(directed()))
    (story / "architecture.json").write_text(json.dumps(ARCH))
    real = tmp_path / "stages" / "sourcing" / "work" / "real"
    real.mkdir(parents=True)
    Image.fromarray(np.full((540, 960, 3), 120, np.uint8)).save(real / "01_floor.jpg")
    (real / "manifest.json").write_text(json.dumps([{"file": "01_floor.jpg", "need": "SP-SP2", "beats": ["P03"],
                                                     "title": "Floor of the exchange", "license": "PD",
                                                     "year": 1963}]))
    (real / "ledger_draft.json").write_text(json.dumps([{"id": "r1", "video_id": "t", "asset_uri": "01_floor.jpg",
                                                         "source_name": "loc", "source_url": "https://x/1",
                                                         "license_type": "public_domain",
                                                         "license_status": "confirmed"}]))
    (real / "credits_draft.txt").write_text("Floor of the exchange: Library of Congress\n")
    return tmp_path


def ctx_for(run: Path, overrides: dict | None = None, ledger=None) -> StageContext:
    (run / "story" / "final.txt").write_text(" ".join(s["vo"] for s in directed()["sentences"]))
    story = StoryOut(title="Salad", script=Artifact.of(run / "story" / "final.txt", run),
                     directed=Artifact.of(run / "story" / "directed_script.json", run))
    real = run / "stages" / "sourcing" / "work" / "real"
    src = SourcingOut(manifest=Artifact.of(real / "manifest.json", run), ledger=Artifact.of(real / "ledger_draft.json", run),
                      root="stages/sourcing/work/real", picks=1, gaps=2)
    work = run / "stages" / "plates" / "work"
    work.mkdir(parents=True, exist_ok=True)
    ov = {"library_db": str(run / "lib.db"), **(overrides or {})}
    return StageContext(run_dir=run, stage="plates", work=work, inputs={"story": story, "sourcing": src},
                        overrides=ov, ledger=ledger or StageLedger(run / "costs.jsonl", {}, 3.0),
                        say=lambda *a, **k: None)


# ---------------------------------------------------------------- scenes

def test_scenes_carry_no_real_name_quote_or_number():
    names = S.real_names(ARCH, directed())
    assert {"Anthony DeAngelis", "DeAngelis", "Haupt", "Bayonne"} <= set(names)
    assert "Investigators" not in names or names  # a role word may stay a role
    out = S.from_architecture(ARCH, directed())
    text = " ".join(s.scene for s in out)
    for bad in ("DeAngelis", "Haupt", "Bayonne", "136", "$", "'"):
        assert bad not in text, (bad, text)
    assert all("early 1960s" in s.scene for s in out)
    assert any(s.source == "metaphor" for s in out) and any(s.source == "gag" for s in out)
    assert not any("portrait" in s.scene.lower() for s in out)   # the house style's `never` and the rights rules
    sp1 = next(s for s in out if "pipes" in s.scene)
    assert sp1.paras == ["P01"]                                  # the set piece's facts place it


def test_generic_rules():
    names = {"Ira Haupt & Co": "org", "Anthony DeAngelis": "person", "New Jersey": "place"}
    g = S.generic("Anthony DeAngelis walks the tanks in New Jersey; Ira Haupt & Co. pays '8,043 contracts'", names)
    assert g.startswith("A man in a suit walks the storage tanks") and "a firm pays" in g and "Jersey" not in g and "8" not in g
    assert "a firm" in g
    assert not S.usable("A portrait of a banker at his desk", [])
    assert not S.usable("customers hoisted out of a pit by a rope", [])
    assert S.usable("a clerk stamps a warehouse receipt at a counter", [])


def test_spread_keeps_every_sequence():
    d = directed()
    many = [S.Scene(id=f"a{k}", scene="x", paras=["P01"]) for k in range(6)] + \
           [S.Scene(id=f"b{k}", scene="y", paras=["P04"]) for k in range(6)]
    got = S.spread(many, d, 4)
    assert len(got) == 4 and {g.id[0] for g in got} == {"a", "b"}


# ---------------------------------------------------------------- the stage

def test_no_provider_is_a_clean_noop(run):
    ctx = ctx_for(run)
    out = run_plates(ctx)
    assert isinstance(out, PlatesOut) and out.plates == 0 and out.usd == 0
    assert out.manifest == ctx.input("sourcing").manifest            # sourcing's pictures pass through
    assert not (ctx.work / "plates").exists() and not (run / "costs.jsonl").exists()
    assert with_plates(ctx).inputs["sourcing"] is ctx.inputs["sourcing"]


def test_paid_provider_without_a_cap_never_starts(run, monkeypatch):
    import studio.plates.stage as st
    monkeypatch.setattr(st, "make_provider", lambda *a: pytest.fail("a paid provider was built without a cap"))
    out = run_plates(ctx_for(run, {"provider": "openrouter:any/model"}))
    assert out.plates == 0 and "no cap" in " ".join(out.notes)
    monkeypatch.setenv("STUDIO_PLATES", "comfyui:qwen2512-t2i")
    assert settings({})["paid"] and settings({})["cap"] == 0


def test_stub_plates_merge_into_manifest_ledger_and_credits(run):
    ctx = ctx_for(run, {"provider": "stub", "max_plates": 4})
    out = run_plates(ctx)
    assert out.plates == 4 and out.provider == "placeholder" and out.usd == 0
    rows = json.loads(ctx.path(out.manifest).read_text())
    real = [r for r in rows if r.get("kind") != "plate"]
    plates = [r for r in rows if r.get("kind") == "plate"]
    assert len(real) == 1 and (ctx.work / real[0]["file"]).is_file()   # the real pick still resolves from here
    assert len(plates) == out.plates
    for r in plates:
        assert r["id"].startswith("plate:") and (ctx.work / r["file"]).is_file() and r["illustrative"]
        assert r["stand_in"] is True and "DeAngelis" not in r["shows"]
    ledger = json.loads(ctx.path(out.ledger).read_text())
    by_uri = {e["asset_uri"]: e for e in ledger}
    for r in plates:
        e = by_uri[Path(r["file"]).name]
        assert e["license_type"] == "generated" and "illustrative" in e["license_detail"]
        assert e["license_status"] == "lead" and "STAND-IN" in e["review_note"]   # stand-ins never publish
    layers = [e for e in ledger if ".d0." in e["asset_uri"]]
    assert len(layers) == out.plates                                  # the renderer's depth layers are covered
    assert "Illustrations:" in (ctx.work / "credits_draft.txt").read_text()
    assert "Library of Congress" in (ctx.work / "credits_draft.txt").read_text()
    assert out.sheet is not None and ctx.path(out.sheet).is_file()
    # the generated-media collection has them, marked illustrative
    from studio.db import connect
    n = connect(run / "lib.db").execute("SELECT COUNT(*) FROM generated_media WHERE illustrative = 1").fetchone()[0]
    assert n == out.plates
    swapped = with_plates(StageContext(run_dir=run, stage="shots", work=run, inputs={**ctx.inputs, "plates": out}))
    assert swapped.inputs["sourcing"] is out


class FakePaid:
    """A paid provider: $0.03 a picture, counting its calls."""
    name = "fakepaid"
    model = "fake-1"

    def __init__(self):
        self.calls = 0

    def estimate_usd(self, w, h):
        return 0.03

    def generate(self, prompt, out, *, width, height, seed, negative_prompt=None, style=None):
        self.calls += 1
        assert "no text" in prompt.lower() or "no text, letters" in prompt
        Image.fromarray(np.random.default_rng(self.calls).integers(0, 255, (270, 480, 3), np.uint8)).save(out)
        return GeneratedMedia(Path(out), Generation(provider="fakepaid", model="fake-1", prompt=prompt, seed=seed), 0.03)


def test_paid_path_is_capped_logged_and_never_pays_twice(run):
    ledger = StageLedger(run / "costs.jsonl", {}, 3.0)
    prov = FakePaid()
    ov = {"provider": "openrouter:any/model", "max_usd": 0.07, "scenes": "architecture"}
    out = run_plates(ctx_for(run, ov, ledger), provider=prov)
    assert prov.calls == 2 and out.plates == 2                       # $0.07 buys two $0.03 pictures, not three
    assert ledger.caps["plates"] == 0.07 and abs(ledger.spent("plates") - 0.06) < 1e-9
    rows = [json.loads(x) for x in (run / "costs.jsonl").read_text().splitlines()]
    assert [r["agent"] for r in rows] == ["plates.image", "plates.image"] and rows[0]["model"] == "fake-1"
    assert any("cap reached" in n for n in out.notes)
    led = json.loads(Path(run / out.ledger.path).read_text())
    assert all(e["license_status"] == "confirmed" for e in led if e["id"].count("plate"))
    # a rerun of the stage (a send-back, a resume) draws the same scenes from its cache: nothing is paid again
    ledger2 = StageLedger(run / "costs.jsonl", {}, 3.0)
    prov2 = FakePaid()
    out2 = run_plates(ctx_for(run, ov, ledger2), provider=prov2)
    assert prov2.calls == 0 and out2.plates == 2 and abs(ledger2.spent("plates") - 0.06) < 1e-9


def test_scene_writer_is_cached_and_capped(run):
    class LLM:
        calls = 0

        def structured(self, **kw):
            LLM.calls += 1
            assert kw["agent"] == "plates.scenes" and "P01" in kw["prompt"]
            return S.PlateScenes(scenes=[
                S.Scene(id="clerk_stamps", scene="A clerk at Allied Crude stamps a receipt at a counter, 1963",
                        paras=["P03", "P99"], why="the paper is made"),
                S.Scene(id="noose", scene="A banker hanging from a rope over a pit", paras=["P04"])])
    ov = {"provider": "stub", "scenes": "llm", "max_usd": 0.5, "max_plates": 2}
    out = run_plates(ctx_for(run, ov), llm=LLM())
    assert LLM.calls == 1
    rec = json.loads((run / "stages" / "plates" / "work" / "plates.json").read_text())["plates"]
    first = next(r for r in rec if r["id"] == "clerk_stamps")
    assert first["source"] == "llm" and "Allied" not in first["scene"] and first["paras"] == ["P03"]
    assert "rope" not in " ".join(r["scene"] for r in rec)            # a macabre scene is refused
    assert "Haupt passed the warehouse receipts" in first["lines"]   # its caption carries its narration
    run_plates(ctx_for(run, ov), llm=LLM())
    assert LLM.calls == 1 and out.plates == 2                        # same prompt: the cached answer
    # without a cap the model writer never runs: the free writer stands in
    LLM.calls = 0
    out = run_plates(ctx_for(run, {"provider": "stub", "scenes": "llm", "max_plates": 3}), llm=LLM())
    assert LLM.calls == 0 and out.plates == 3 and any("cap reached" in n for n in out.notes)


# ---------------------------------------------------------------- the planner uses them

def test_planner_takes_plates_from_the_merged_manifest(run, tmp_path):
    """The plates stage's manifest is read by the planner's loader as plate assets, and on ep01's script they
    replace type cards (tags only: no CLIP in tests)."""
    from studio.planner.inputs import load_manifest
    from studio.planner.plan import plan_shots
    from tests.test_shot_planner import episode

    ctx = ctx_for(run, {"provider": "stub", "max_plates": 2})
    out = run_plates(ctx)
    assets = load_manifest(ctx.path(out.manifest))
    kinds = {a.kind for a in assets}
    assert kinds == {"photo", "plate"} and all(a.id.startswith("plate:") for a in assets if a.kind == "plate")
    # ep01 plates, as the stage writes them: scenes for its abstract lines
    rows = []
    pdir = tmp_path / "ep"
    (pdir / "plates").mkdir(parents=True)
    for name, scene in (("pawn", "a pawnshop counter, a pledged ticket, a loan against the program"),
                        ("vault", "an offshore vault holding the loyalty program, lenders at the door"),
                        ("phone", "a traveller's phone showing miles, the member left holding the IOU"),
                        ("cart", "a drinks cart in the aisle, the airline prints its own currency"),
                        ("chair", "a lender's chair at a long table, the collateral weighed")):
        Image.fromarray(np.full((108, 192, 3), 60, np.uint8)).save(pdir / "plates" / f"plate_{name}.jpg")
        rows.append({"id": f"plate:{name}", "kind": "plate", "file": f"plates/plate_{name}.jpg", "shows": scene,
                     "why": scene})
    (pdir / "manifest.json").write_text(json.dumps(rows))
    base = episode(pdir, assets=False)
    sp0, _ = plan_shots(base, beam=8, repair_rounds=0, embed=False, say=lambda *_: None)
    withp = episode(pdir, assets=False)
    withp.assets += load_manifest(pdir / "manifest.json")
    sp1, _ = plan_shots(withp, beam=8, repair_rounds=0, embed=False, say=lambda *_: None)
    used = [s for s in sp1.shots if s.component == "illustration_plate"]
    assert used and all(s.asset.startswith("plate:") for s in used)
    cards = lambda sp: sum(s.move == "text_card" for s in sp.shots)  # noqa: E731
    assert cards(sp1) < cards(sp0)


def test_plates_sit_between_sourcing_and_shots_in_the_dag():
    from studio.run.pipeline import STAGES, Package, Shots
    assert STAGES.index("sourcing") < STAGES.index("plates") < STAGES.index("shots")
    assert "plates" in Shots.needs and "plates" in Package.wants   # a need: every run to package reaches it


def test_scarce_plates_are_held_for_the_lines_they_fit_not_spent_in_the_opening(tmp_path):
    """A plate is shown once. The left-to-right search used to spend every plate on the first line it fitted (all five
    in ep01's first 75 s); matched to its best starved line first, they spread across the film."""
    from studio.planner.inputs import load_manifest
    from studio.planner.plan import plan_shots
    from tests.test_shot_planner import episode

    pdir = tmp_path / "ep"
    (pdir / "plates").mkdir(parents=True)
    rows = []
    for name, scene in (("pawn", "a pawnshop counter, a pledged ticket, a loan against the program"),
                        ("vault", "an offshore vault holding the loyalty program, lenders at the door"),
                        ("phone", "a traveller's phone showing miles, the member left holding the IOU"),
                        ("cart", "a drinks cart in the aisle, the airline prints its own currency"),
                        ("chair", "a lender's chair at a long table, the collateral weighed")):
        Image.fromarray(np.full((108, 192, 3), 60, np.uint8)).save(pdir / "plates" / f"plate_{name}.jpg")
        rows.append({"id": f"plate:{name}", "kind": "plate", "file": f"plates/plate_{name}.jpg", "shows": scene,
                     "why": scene})
    (pdir / "manifest.json").write_text(json.dumps(rows))
    inp = episode(pdir, assets=False)
    inp.assets += load_manifest(pdir / "manifest.json")
    sp, _ = plan_shots(inp, beam=8, repair_rounds=0, embed=False, say=lambda *_: None)
    starts = sorted(s.start for s in sp.shots if s.component == "illustration_plate")
    assert len(starts) == 5
    assert starts[-1] > 0.6 * sp.shots[-1].end, starts          # the last plate in the film's last stretch
    assert all(c - a >= 60 for a, c in zip(starts, starts[2:])), starts   # never three inside a minute


def test_a_plate_leans_to_the_paragraphs_it_was_drawn_for():
    from types import SimpleNamespace as NS

    from studio.planner.moves import _beat_fit
    units = [NS(para=p) for p in ("P01", "P01", "P02", "P03", "P04")]
    assert _beat_fit(units, units[3], ["P03"]) == 0.12
    assert _beat_fit(units, units[2], ["P03"]) == 0.04
    assert _beat_fit(units, units[0], ["P03"]) < 0
    assert _beat_fit(units, units[0], None) == 0.0 and _beat_fit(units, units[0], []) == 0.0


def test_texture_stills_are_held_like_plates_but_a_storys_own_photos_are_not(tmp_path):
    """Texture photos (generic period b-roll, studio/sourcing/texture.py) are single-use and fit few lines: they get a
    home line like plates. The story's own pictures keep their ordinary picks (ep01's plan eval is unchanged)."""
    from studio.editorial.variety import load_rules
    from studio.planner.inputs import load_manifest
    from studio.planner.intent import extract
    from studio.planner.search import Planner
    from studio.planner.units import make_units
    from tests.test_shot_planner import episode

    pdir = tmp_path / "ep"
    pdir.mkdir(parents=True)
    rows = []
    for name, use, shows in (("tex", "texture", "an airport departures board"), ("own", "", "an airport departures board")):
        Image.fromarray(np.full((720, 1280, 3), 90, np.uint8)).save(pdir / f"{name}.jpg")
        rows.append({"id": name, "file": f"{name}.jpg", "shows": shows, "suggested_use": use, "licence": "PD",
                     "width": 1280, "height": 720, "texture_terms": ["airport", "airline"]})
    (pdir / "manifest.json").write_text(json.dumps(rows))
    inp = episode(pdir, assets=False)
    inp.assets += load_manifest(pdir / "manifest.json")
    units = make_units(inp)
    extract(inp, units)
    P = Planner(inp, units, load_rules(), beam=4)
    assert "photo:own" not in P.plate_home
    offered = any(c.asset == "photo:tex" for cs in P.static for c in cs)
    assert offered and "photo:tex" in P.plate_home


def test_a_texture_subject_is_shown_as_often_as_the_narration_names_it_and_never_twice_close(tmp_path):
    """The salad-oil back half showed three cotton fields for one paragraph that says "cottonseed": each still was a
    different file, so no reuse rule saw it. A subject (sourcing's texture need) is capped at 1 + paragraphs // 2
    uses, spaced 90 s; the caps give way only after the lint's own bans (one more type card is the better cut)."""
    from studio.editorial.variety import load_rules
    from studio.planner.inputs import load_manifest
    from studio.planner.intent import extract
    from studio.planner.search import Planner
    from studio.planner.units import make_units
    from tests.test_shot_planner import episode

    pdir = tmp_path / "ep"
    pdir.mkdir(parents=True)
    rows = []
    for k in range(4):
        Image.fromarray(np.full((720, 1280, 3), 60 + 30 * k, np.uint8)).save(pdir / f"tx{k}.jpg")
        rows.append({"id": f"tx{k}", "file": f"tx{k}.jpg", "shows": "an airport departures board",
                     "suggested_use": "texture", "need": "TX-AIRPORT", "texture_beats": ["P02", "P05"],
                     "licence": "PD", "width": 1280, "height": 720, "texture_terms": ["airport", "airline", "flight"]})
    (pdir / "manifest.json").write_text(json.dumps(rows))
    inp = episode(pdir, assets=False)
    inp.assets += load_manifest(pdir / "manifest.json")
    units = make_units(inp)
    extract(inp, units)
    P = Planner(inp, units, load_rules(), beam=4)
    assert P.tx_subject["photo:tx0"] == ("TX-AIRPORT", 2)
    assert sum(1 for cs in P.static for c in cs if (c.asset or "").startswith("photo:tx")) > 4   # offered widely
    final = P.run()
    used = sorted(p.start for p in final.picks if (p.cand.asset or "").startswith("photo:tx"))
    broke = {b for _, b, _ in final.relaxed}
    assert len(used) <= 2 or "subject_cap" in broke
    assert all(b - a >= 90 for a, b in zip(used, used[1:])) or "subject_near" in broke
    assert used, "the subject is still shown"
    # the rule itself, on a state that has shown the subject: too soon, then too often
    from studio.planner.search import Pick, State
    cands = {c.asset: (c, u) for u, cs in zip(units, P.static) for c in cs if (c.asset or "").startswith("photo:tx")}
    (c0, u0), (c1, u1), (c2, u2) = [cands[f"photo:tx{k}"] for k in range(3)]
    shown = lambda *ts: State(picks=tuple(Pick(u0.idx, c0, t, t + 4) for t in ts))  # noqa: E731
    assert "subject_near" in P._hard_rest(shown(u1.start - 30), c1, u1)
    assert "subject_cap" in P._hard_rest(shown(u1.start - 400, u1.start - 200), c1, u1)
    assert not {"subject_near", "subject_cap"} & set(P._hard_rest(shown(u1.start - 200), c1, u1))
    R = Planner.RELAX_ORDER
    assert R.index("banned") < R.index("subject_near") < R.index("subject_cap") < R.index("reuse")
