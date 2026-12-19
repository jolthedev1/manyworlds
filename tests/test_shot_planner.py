"""The shot planner (studio/planner): decision table, budgets by construction, word sync, send-back on scarcity,
determinism, and the realised RenderPlan. The episode is ep01's script lab (examples/ep01_airline_bank/script_lab_v3)
with synthetic word timings and a synthetic asset library (no media files: planning reads text, not pixels)."""
from __future__ import annotations

import json
import re
from pathlib import Path

import pytest

from studio.editorial.variety import load_rules
from studio.planner.inputs import load_lab_episode, tokens
from studio.planner.intent import extract
from studio.planner.model import Asset
from studio.planner.moves import Matcher, unit_candidates
from studio.planner.plan import lint_shotplan, plan_shots, realize, shotlist_md
from studio.planner.units import make_units
from studio.schemas.migrations import migrate

LAB = Path("examples/ep01_airline_bank/script_lab_v3")
SOURCES = Path("examples/ep01_airline_bank/sources.json")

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


def synthetic_words(final: str) -> list[list]:
    out, t = [], 0.3
    for para in [p for p in final.strip().split("\n\n") if p.strip()]:
        for tok in tokens(para):
            out.append([tok, round(t, 3), round(t + 0.27, 3)])
            t += 0.33 + (0.35 if re.search(r"[.?!]$", tok) else 0.0)
        t += 0.6
    return out


def episode(tmp: Path, *, assets: bool = True):
    final = (LAB / "final.txt").read_text()
    (tmp / "words.json").write_text(json.dumps(synthetic_words(final)))
    inp = load_lab_episode(LAB, tmp, video_id="t_ep01", title="The Day United Pawned Its Frequent Flyers",
                           manifests=[], sources=SOURCES, diagram="money_pipe")
    if assets:
        for aid, text, year in PHOTOS:
            inp.assets.append(Asset(id=aid, kind="photo", file=tmp / f"{aid}.jpg", text=text, credit="Test, CC BY",
                                    year=year, width=1920, height=1080, archive=year < 1975))
        inp.assets.append(Asset(id="exec_kirby", kind="portrait", file=tmp / "k.jpg", text="Scott Kirby portrait",
                                credit="Test", year=2018, people=["Scott Kirby"], width=960, height=1200))
        for vid, text in VIDEOS:
            inp.assets.append(Asset(id=vid, kind="video", file=tmp / f"{vid}.mp4", text=text, credit="Test, CC BY",
                                    duration=45.0, windows=[(1.0, 7.0), (12.0, 7.0), (23.0, 7.0), (34.0, 7.0)]))
        for name, scene in (("till", "a cash till, money"), ("pawnshop", "a pawnshop counter, a pledged ticket"),
                            ("asleep", "a man asleep at night, the clock"), ("signing", "a pen signing a loan")):
            inp.assets.append(Asset(id=f"plate:{name}", kind="plate", file=tmp / f"{name}.jpg", text=f"{name} {scene}",
                                    credit="Illustration"))
    return inp


@pytest.fixture(scope="module")
def planned(tmp_path_factory):
    tmp = tmp_path_factory.mktemp("ep")
    inp = episode(tmp)
    sp, rep = plan_shots(inp, beam=16, repair_rounds=1, say=lambda *_: None)
    return inp, sp, rep


def _units(tmp):
    inp = episode(tmp)
    units = make_units(inp)
    extract(inp, units)
    return inp, units


def test_units_are_contiguous_and_bounded(tmp_path):
    inp, units = _units(tmp_path)
    assert len(units) > 60
    for a, b in zip(units, units[1:]):
        assert abs(a.end - b.start) < 1e-6
    assert all(2.0 <= u.dur <= 9.0 for u in units)


def test_decision_table(tmp_path):
    """The eligibility table (VISUAL_AUDIT §4.2): what each kind of line can become."""
    inp, units = _units(tmp_path)
    R = load_rules()
    M = Matcher(inp, units)
    cmax: dict = {}
    for u in units:
        for f in u.intent.figures:
            cmax[(u.chapter, f.unit)] = max(cmax.get((u.chapter, f.unit), 0.0), f.magnitude)

    def cands(pred):
        u = next(u for u in units if pred(u))
        return u, unit_candidates(inp, units, u, M, R, chapter_max=cmax, read_before={})

    # a passage read verbatim -> doc_pull, captions off while it is read, highlight synced to the words
    u, cs = cands(lambda u: u.intent.quote is not None and u.intent.quote.verbatim and "nimbly" in u.intent.quote.highlight)
    doc = next(c for c in cs if c.move == "doc_pull")
    assert doc.relevance >= 0.9 and doc.captions_off and doc.syncs[0][0] == "highlight"
    assert doc.props["highlight"] in doc.props["text"]
    # a money figure early in the line -> a hero card that lands ON the figure's word (count roll: no spoiler)
    u, cs = cands(lambda u: any(f.unit == "$" and f.t0 - u.start < 1.0 for f in u.intent.figures))
    hero = next(c for c in cs if c.component == "hero_number")
    f = next(f for f in u.intent.figures if f.unit == "$")
    assert hero.props["count"] == "roll" and abs(hero.syncs[0][2] - f.t0) < 0.05
    # the film's first dated event -> never a one-dot timeline (was: a timeline of one event). The date itself
    # instead: a calendar page (the day or the month; a year alone gets the year's page, the year written in on its
    # word), landing on the date's word
    u, cs = cands(lambda u: u.intent.dates)
    assert not any(c.component == "timeline" for c in cs)
    e = u.intent.dates[0]
    cal = next(c for c in cs if c.component == "calendar")
    assert cal.move == "timeline_scrub" and cal.syncs[0][0] == "land" and abs(cal.syncs[0][2] - e.t) < 0.05
    # ("It took what the program earned in 2019" names nobody: the year's page carries no label)
    assert e.date == "2019" and cal.props["mode"] == "year" and cal.props["year"] == 2019
    assert "label" not in cal.props and not e.label
    # a later dated event, once the story has an earlier date -> a timeline whose node reveals on its word
    tls = [c for v in units if v.intent.dates
           for c in unit_candidates(inp, units, v, M, R, chapter_max=cmax, read_before={}) if c.component == "timeline"]
    assert tls and all(len(c.props["events"]) >= 2 for c in tls)
    assert all(c.move == "timeline_scrub" and c.syncs and c.syncs[0][0] == "reveal" for c in tls), [(c.props, c.syncs) for c in tls]
    # a named person with a licensed portrait -> portrait_frame (people)
    u, cs = cands(lambda u: any(e.kind == "person" and e.name == "Scott Kirby" for e in u.intent.entities))
    assert any(c.move == "portrait_frame" for c in cs)
    # footage is never cut under a verbatim read
    u, cs = cands(lambda u: u.intent.quote is not None and u.intent.quote.verbatim)
    assert not any(c.kind == "video" for c in cs)


def test_mechanism_events_follow_the_story(tmp_path):
    inp, units = _units(tmp_path)
    states = [u.intent.mechanism.state for u in units if u.intent.mechanism and u.intent.mechanism.source != "reveal"]
    assert states == sorted(states, key=lambda s: int(s[1:])) and states[0] == "S1" and len(set(states)) >= 8


RELAXED_AS = {"variety_share": {"variety_share"}, "variety_window": {"window_variety"},
              "back_to_back": {"back_to_back"}, "hold_cap": {"hold"}, "text_repeat": {"text_repeat"},
              "hero_spacing": {"hero_spacing", "text_cards"}, "variety_gap": {"real_gap", "footage_gap", "reserve"}}


def test_budgets_hold_by_construction_or_are_reported(planned):
    """Budgets are hard constraints in the search: a lint major can only appear where the planner itself relaxed
    that constraint and said so (a violation in the plan, or a send-back to sourcing). Sync is never relaxed."""
    inp, sp, rep = planned
    found, stats = lint_shotplan(sp, inp, load_rules())
    major = [f for f in found if f.severity in ("critical", "major")]
    relaxed = [(t, what) for t, what, _ in rep["relaxed"]]
    for f in major:
        assert f.check in RELAXED_AS, f"{f.check}: {f.detail}"
        span = (f.data or {}).get("span") or [f.at - 60, f.at + 120]
        assert any(what in RELAXED_AS[f.check] and span[0] - 60 <= t <= span[1] + 60 for t, what in relaxed), \
            f"unreported: {f.check} {f.detail}"
    gaps = [f for f in major if f.check == "variety_gap"]
    if gaps:
        assert any(x.send_back_to == "sourcing" for x in sp.sendbacks)
    # every shot explains itself
    for s in sp.shots[:-1]:
        assert s.reason and s.move and s.family
    assert sum(1 for s in sp.shots if s.alternatives) > 0.8 * len(sp.shots)
    # designed camera moves on at least half the non-footage shots
    assert stats["designed_camera_share"] >= 0.5


def test_diagram_changes_state_only_on_mechanism_events(planned):
    inp, sp, rep = planned
    mech = {u.id for u in make_units(inp)}  # ids exist
    changes = [s for s in sp.shots if s.component == "money_pipe" and s.props.get("from_state")
               and s.props["from_state"] != s.props.get("state")]
    # a state's change lands on its mechanism event, or (when that line went to another shot) is owed to the next
    # diagram shot, so the new drawing is never cut to cold
    assert changes and all("fires S" in s.reason or "owed since" in s.reason for s in changes) and mech


def test_syncs_land_on_their_words(planned):
    inp, sp, rep = planned
    said = [(re.sub(r"[^a-z0-9]", "", w.lower()), a) for w, a, _ in inp.words]
    for s in sp.shots:
        for x in s.syncs:
            assert s.start - 0.01 <= x["t"] <= s.end, (s.id, x)
    heroes = [s for s in sp.shots if s.component == "hero_number" and s.syncs]
    assert heroes
    for s in heroes:
        t = s.syncs[0]["t"]
        assert any(abs(a - t) < 0.01 for _, a in said), s.id


def test_scarcity_becomes_a_sourcing_request(tmp_path):
    inp = episode(tmp_path, assets=False)
    sp, rep = plan_shots(inp, beam=4, repair_rounds=0, say=lambda *_: None)
    assert sp.sendbacks and all(x.send_back_to == "sourcing" for x in sp.sendbacks)
    assert any("real pictures" in x.message for x in sp.sendbacks)


def test_deterministic(tmp_path):
    a = episode(tmp_path / "a" if (tmp_path / "a").mkdir() is None else tmp_path)
    b = episode(tmp_path / "b" if (tmp_path / "b").mkdir() is None else tmp_path)
    sa, _ = plan_shots(a, beam=4, repair_rounds=0, say=lambda *_: None)
    sb, _ = plan_shots(b, beam=4, repair_rounds=0, say=lambda *_: None)
    strip = lambda sp: [(s.id, s.move, s.asset, json.dumps(s.props, sort_keys=True), s.syncs) for s in sp.shots]
    assert strip(sa) == strip(sb)


def test_realize_builds_a_valid_render_plan(planned, tmp_path):
    inp, sp, rep = planned
    rp = realize(sp, tmp_path / "public", dry=True)
    assert rp.schema_version == "1.3" and len(rp.beats) == len(sp.shots)
    assert rp.beats[-1].graphic["component"] == "title_card"
    # graphics carry designed pushes, footage none, the diagram its own focus travel
    for b, s in zip(rp.beats, sp.shots):
        if b.kind == "video":
            assert b.camera.move == "static"
        if s.component == "money_pipe":
            assert b.camera.move == "static"
    # captions run on while a document is read verbatim (QC caption_gap: every spoken line has a caption)
    off = [s.captions_off for s in sp.shots if s.captions_off]
    if off:
        a, b = off[0]
        f = lambda t: int(round(t * rp.fps))
        assert any(c.start_frame < f(b) and c.end_frame > f(a) for c in rp.captions)
    md = shotlist_md(sp)
    assert "why:" in md and "not:" in md


def test_render_plan_migration_adds_callback():
    old = {"schema_version": "1.2", "video_id": "x"}
    assert migrate("render_plan", old)["schema_version"] == "1.3"


# ---------------------------------------------------------------- v9.1: framing, clip reuse, number moves, score

def test_pipe_framing_never_cuts_a_node():
    """Every named focus in every state: the bounds fit keeps its targets in the safe area and cuts no node
    (a node is wholly in frame or wholly out); punch-ins actually punch in; wide shots use the frame."""
    from studio.planner.framing import CROP_OK, FOCUS_ON, PIPE_STATE_ADDS, SAFE, cut, pipe_cam, to_screen, union, visible
    for state in PIPE_STATE_ADDS:
        if state == "S7":
            continue
        for focus in ["all"] + list(FOCUS_ON):
            for exits in (False, True):
                props = {"state": state, "focus": focus, "exits": exits}
                cam = pipe_cam(props)
                vis = visible(state, exits=exits)
                assert not cut(cam, [e for e in vis if e not in CROP_OK]), (props, cam)
                on = [t for t in FOCUS_ON.get(focus, ()) if t in vis and not (focus == "machine" and t == "card")]
                if on and focus != "all":
                    sb = to_screen(union(on), cam)
                    assert sb[0] >= SAFE[0] - 49 and sb[2] <= SAFE[2] + 49 and sb[1] >= SAFE[1] - 49 and sb[3] <= SAFE[3] + 49
    # the exit row spans x 440..1580 (its words 1.5 em apart, round 8): the exits shot still pushes in well past wide
    assert pipe_cam({"state": "S2", "focus": "exits", "exits": True})[2] >= 1.25
    assert pipe_cam({"state": "S2", "focus": "reservoir"})[2] >= 1.4
    assert pipe_cam({"state": "S4", "focus": "all"})[2] >= 1.0


def test_pipe_cameras_chain_frame_exact(planned, tmp_path):
    inp, sp, rep = planned
    rp = realize(sp, tmp_path / "public", dry=True)
    last = None
    for b in rp.beats:
        g = b.graphic or {}
        if g.get("component") != "money_pipe":
            continue
        p = g["props"]
        if p.get("state") == "S7":
            last = None
            continue
        assert p.get("cam") and len(p["cam"]) == 3
        if last is not None and p.get("from_cam"):
            assert list(p["from_cam"]) == list(last)
        last = p["cam"]


def test_same_clip_not_within_a_minute_and_capped(tmp_path):
    from studio.planner.search import Planner, State
    from studio.planner.plan import end_candidate
    inp, units = _units(tmp_path)
    R = load_rules()
    _, span = end_candidate(inp, units, R)
    P = Planner(inp, units, R, beam=2, end_card=span)
    u = units[20]
    c = next(c for c in P.static[u.idx] if c.asset and "@" in c.asset)
    base = c.asset.split("@")[0]
    near = State(clips=((base, u.start - 30.0),))
    assert "clip_near" in P._hard(near, c, u)
    far = State(clips=tuple((base, u.start - 100.0 - 70 * k) for k in range(3)))
    assert "clip_cap" in P._hard(far, c, u)
    assert not {"clip_near", "clip_cap"} & set(P._hard(State(), c, u))


def test_planned_film_never_repeats_a_clip_within_a_minute(planned):
    inp, sp, rep = planned
    seen: dict[str, list[float]] = {}
    for s in sp.shots:
        if s.asset and "@" in s.asset:
            seen.setdefault(s.asset.split("@")[0], []).append(s.start)
    for base, ts in seen.items():
        assert all(b - a >= 60 for a, b in zip(ts, ts[1:])), (base, ts)


def test_number_moves_from_the_words(tmp_path):
    inp, units = _units(tmp_path)
    R = load_rules()
    M = Matcher(inp, units)
    cmax: dict = {}
    for u in units:
        for f in u.intent.figures:
            cmax[(u.chapter, f.unit)] = max(cmax.get((u.chapter, f.unit), 0.0), f.magnitude)
    allc = {u.id: unit_candidates(inp, units, u, M, R, chapter_max=cmax, read_before={}) for u in units}
    # "one mile in seven" -> a unit grid of 7, one lit on "seven"
    u = next(u for u in units if "one mile in seven" in u.text.lower())
    g = next(c for c in allc[u.id] if c.component == "unit_grid")
    assert g.props["total"] == 7 and g.props["count"] == 1 and g.props["headline"] == "1 in 7" and g.move == "count_unit"
    # "three airlines ... about twenty six billion" totals the ledger of what was borrowed: entries add up
    u = next(u for u in units if "twenty six billion" in u.text.lower())
    led = next(c for c in allc[u.id] if c.component == "running_ledger")
    assert led.move == "ledger_post" and led.props["total"]["value"] == pytest.approx(25.8, abs=0.3)
    assert abs(sum(r["value"] for r in led.props["rows"]) - led.props["total"]["value"]) < 0.06
    # a scale chart only for one kind of quantity (a per-day rate is never set against a stock)
    for cs in allc.values():
        for c in cs:
            if c.component == "scale_chart":
                a, b = (i["magnitude"] for i in c.props["items"])
                assert max(a, b) / min(a, b) >= 10
                # was: '$4 of financing for one' set against '$8M' as a 2,000,000x chart (a price against a sum)
                assert min(a, b) >= 1000 and max(a, b) / min(a, b) <= 1000
    from studio.schemas.graphics import validate_props
    for c in [c for cs in allc.values() for c in cs if c.component in ("unit_grid", "running_ledger", "scale_chart")]:
        validate_props(c.component, c.props)


def test_number_move_schemas_refuse_wrong_sums_and_close_scales():
    from pydantic import ValidationError
    from studio.schemas.graphics import validate_props
    rows = [{"label": "a", "value": 6.8}, {"label": "b", "value": 9}]
    validate_props("running_ledger", {"rows": rows, "total": {"value": 15.8}})
    with pytest.raises(ValidationError):
        validate_props("running_ledger", {"rows": rows, "total": {"value": 26}})
    with pytest.raises(ValidationError):
        validate_props("scale_chart", {"items": [{"label": "a", "value": 10}, {"label": "b", "value": 12}]})
    with pytest.raises(ValidationError):
        validate_props("unit_grid", {"total": 7, "count": 9, "headline": "9 in 7"})


def test_library_generator_serves_cached_takes_only(tmp_path):
    import numpy as np
    from studio.score import aio
    from studio.score.generate import Brief, Take
    from studio.planner.scoring import LibraryGenerator, sections_for
    cache = tmp_path / "mc"
    for k, (mood, secs, prov) in enumerate([("tense", 40.0, "acestep"), ("tense", 20.0, "synth"), ("resolve", 60.0, "acestep")]):
        d = cache / f"t{k}"
        d.mkdir(parents=True)
        aio.write(d / "take.wav", np.zeros((48000, 2)))
        Take(d / "take.wav", k, prov, "m", Brief(caption="x", seconds=secs, mood=mood), secs).save_sidecar()
    gen = LibraryGenerator(cache)
    got = gen.generate(Brief(caption="y", seconds=30.0, mood="tense"), tmp_path / "out", seeds=[0, 1])
    assert [t.provider for t in got] == ["acestep", "synth"] and all(t.path.exists() for t in got)
    near = gen.generate(Brief(caption="y", seconds=30.0, mood="triumph"), tmp_path / "o2", seeds=[0])
    assert near and near[0].brief.mood == "resolve"          # the nearest mood the library has
    assert gen.generate(Brief(caption="y", seconds=30.0, mood="drive"), tmp_path / "o3", seeds=[0])  # drive -> tense
    secs = sections_for([], [(0.0, "a"), (60.0, "b"), (120.0, "c"), (180.0, "d")], 240.0)
    assert secs[0].role == "hook" and secs[-1].role == "coda" and secs[-1].end == 240.0


def test_clip_tokenizer_matches_openai(tmp_path):
    from studio.planner.embed import MODEL_DIR, Tokenizer
    if not (MODEL_DIR / "vocab.json").exists():
        pytest.skip("CLIP vocabulary not downloaded")
    assert Tokenizer(MODEL_DIR).encode("a photo of a cat") == [49406, 320, 1125, 539, 320, 2368, 49407]


def test_relevance_calibration_prefers_the_matching_picture():
    import numpy as np
    from studio.planner.embed import Relevance
    rng = np.random.default_rng(0)
    img = rng.normal(size=(6, 8)).astype(np.float32)
    img /= np.linalg.norm(img, axis=1, keepdims=True)
    line = img[2] * 0.3 + rng.normal(size=8).astype(np.float32) * 0.05
    line /= np.linalg.norm(line)
    R = Relevance([f"a{i}" for i in range(6)], img * 0.27, img * 0.9, line[None], [f"a{i}" for i in range(6)])
    scores = [R.score(0, f"a{i}")[2] for i in range(6)]
    assert int(np.argmax(scores)) == 2 and max(scores) > 0.7 and min(scores) < 0.5
    assert R.score(0, "a2@12") == R.score(0, "a2")           # a footage window falls back to its clip


def test_a_figure_label_never_crosses_into_the_next_sentence():
    """Was: the salad-oil ledger card read '. It had borrowed' (the words after '$8M' ran past the full stop)."""
    from types import SimpleNamespace as NS
    from studio.planner.moves import fig_label
    u = NS(text="Haupt lent it eight million dollars. It had borrowed the money itself.",
           intent=NS(labels={}))
    f = NS(spoken="eight million dollars", key=lambda: "k")
    lab = fig_label(u, f, 3)
    assert not lab.startswith((".", ",")) and "borrowed" not in lab, lab


def test_a_model_type_card_must_be_the_lines_own_words_and_stand_alone():
    from studio.planner.llm import type_card_ok
    said = "Then Haupt passes most of those receipts on to banks."
    assert type_card_ok("RECEIPTS ON TO BANKS", said)
    assert not type_card_ok("HAUPT'S OWN CAPITAL WAS", "Haupt's own capital was about eight million dollars.")
    assert not type_card_ok("THE BANKS LENT BILLIONS", said)          # 'lent', 'billions' are not said
    assert not type_card_ok("BANKS", said)                            # one word is not a card
