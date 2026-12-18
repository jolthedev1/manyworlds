"""Rebuild the offline end-to-end fixture (tests/test_e2e_golden.py): the recorded provider answers a tiny
episode needs to go from topic to package through `studio run` with no network and no spend.

    PYTHONPATH=. python fixtures/e2e/make_fixture.py

It records through the same machinery a live run uses, so the e2e test replays exactly what it would replay
from a real recording:

- cassette/  script engine (story + fact gate): `RecordingLLM` / `RecordingSearch` over scripted answers,
             replayed with STUDIO_PIPELINE_LLM=replay:<dir> / STUDIO_PIPELINE_SEARCH=replay:<dir>
- http/      sourcing: `CassetteHttp` in record mode over a scripted Wikimedia / LoC API (public-domain
             files, generated pictures), replayed with STUDIO_SOURCING_HTTP=replay

The answers are written by hand for a ~25 s, three-paragraph script; nothing here came from a paid call.
Running it again rewrites both directories (the e2e test fails if a stage starts asking for an answer the
cassette lacks, which is the point: re-record when a stage's calls change on purpose).
"""
from __future__ import annotations

import contextlib
import io
import shutil
import socket
import sys
from pathlib import Path
from urllib.parse import unquote

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(ROOT))

TOPIC = "why a penny costs more than a cent"
BRIEF = ("Angle: the coin that loses money. The penny cost the Mint almost four cents to make, so every one it "
         "struck was a loss, until the presses stopped. Audience: curious adults; tone: dry, exact.")
# Fake role names: replay ignores the model, but the judge rule needs families other than the author's.
ROLES = {"author": "house/author", "generic": "plain/generic", "judges": ["east/judge", "west/judge"],
         "rubric": ["east/rubric", "west/rubric"], "angle_judges": ["east/angle", "west/angle"],
         "research": "east/research", "search": "east/search", "extract": "east/extract", "verify": "west/verify",
         "fixer": "house/fixer", "display": "house/display"}

PARAS = [
    ["In twenty twenty-four, the United States Mint spent almost four cents to make a single penny.",
     "Every coin it struck lost money."],
    ["Zinc and copper cost more each year, and the presses never got cheaper.",
     "So the Mint kept losing money by making money."],
    ["In twenty twenty-five, the Treasury told the presses to stop.",
     "The penny had become the only coin worth less than it cost to make."],
]
DISPLAY = {
    "In twenty twenty-four, the United States Mint spent almost four cents to make a single penny.":
        "In 2024, the United States Mint spent almost 4 cents to make a single penny.",
    "In twenty twenty-five, the Treasury told the presses to stop.": "In 2025, the Treasury told the presses to stop.",
}
SCRIPT = "\n\n".join(" ".join(p) for p in PARAS)
GENERIC = ("The penny is a small coin. It is made by the Mint. It costs money to make. " * 6).strip()
MINT_URL = "https://www.usmint.gov/about/reports/annual-report-2024"
FACTS = {"facts": [
    {"id": "F01", "fact": "In fiscal 2024 a penny cost the United States Mint 3.69 cents to make", "status": "PRIMARY",
     "source_url": MINT_URL, "source": "US Mint annual report",
     "quote": "the unit cost of the penny was 3.69 cents", "seen_via": "search-excerpt", "note": ""},
    {"id": "F02", "fact": "In 2025 the Treasury ordered the Mint to stop striking pennies", "status": "PRESS",
     "source_url": "https://www.example.org/penny-ends", "source": "Press report",
     "quote": "the Treasury ordered an end to penny production", "seen_via": "search-excerpt", "note": ""}],
    "do_not_say": ["that the penny is no longer legal tender"], "conflicts": []}
TQ = {"questions": [{"id": "Q1", "question": "How much does a penny cost to make?",
                     "anchors": ["penny|pennies", "cent|cents"]}]}


def _verdict(new_first: bool) -> dict:
    w = "1" if new_first else "2"
    return {"reasoning": "The first-person stake and the single number carry it.", "keep_30s_1": 80, "keep_30s_2": 60,
            "keep_2min_1": 70, "keep_2min_2": 50, "keep_5min_1": 60, "keep_5min_2": 40, "hook_30s": w,
            "clarity_for_the_ear": w, "value_per_minute": w, "entertaining": w, "takeaway": w, "trust": "tie",
            "watch_to_end": w, "overall": w, "confidence": "high", "first_click_away_1": "none",
            "first_click_away_2": "none"}


class ScriptedLLM:
    """The scripted 'provider': one answer per agent (by name), validated against the caller's schema."""

    def __init__(self):
        from studio import craft as house
        dims = [d["id"] for d in house.load()["critic_rubric"]["dimensions"]]
        self.rubric = {**{d: 8.0 for d in dims}, "exits_per_3_min": 0.3, "notes": "clear and short"}
        self.calls: list[str] = []

    def answer(self, agent: str, prompt: str):
        sents = [s for p in PARAS for s in p]
        fixed = {
            "script.topic_questions": TQ,
            "script.research.plan": {"questions": ["what does a penny cost to make"], "primary_urls": [], "fred": [],
                                     "edgar": []},
            "script.research.compile": FACTS,
            "script.beats": {"title": "The Coin That Loses Money", "thumbnail": "a penny on a price tag",
                             "central_question": "why keep making a coin that loses money?",
                             "question_ladder": ["what does a penny cost (0:00 -> 0:08)"],
                             "midpoint_flip": "making money lost money", "payoff": "the presses stop",
                             "takeaway": "a coin's face value and its cost are different numbers",
                             "spine_name": "The Loss Ledger", "spine_tokens": ["penny", "mint"],
                             "states": [{"id": "S1", "label": "cost", "shows": "a penny and its cost"}],
                             "beats": [{"id": f"P{i + 1:02d}", "at": f"0:{i * 8:02d}", "purpose": p,
                                        "facts": ["F01"] if i == 0 else ["F02"] if i == 2 else [],
                                        "spine_state": "S1", "answers": ["Q1"] if i == 0 else []}
                                       for i, p in enumerate(("the cost", "why it grew", "the end"))],
                             "honesty_clauses": ["the cost is the Mint's own unit cost"]},
            "script.draft.d1": {"script": SCRIPT, "notes": "three beats, one number, a clean ending"},
            "script.generic": {"script": GENERIC, "notes": "plain baseline"},
            "script.display": {"lines": [DISPLAY.get(s, s) for s in sents]},
            # fact gate: two claims, both settled by the facts file; nothing to fix
            "factcheck.extract": {"claims": [
                {"id": "C01", "sentence": 0, "kind": "number", "claim": "A penny cost the Mint almost 4 cents in 2024",
                 "spoken_span": "almost four cents", "display_span": "almost 4 cents", "quote": "", "on_screen": False,
                 "fact_ids": ["F01"], "priority": "high"},
                {"id": "C02", "sentence": 4, "kind": "event", "claim": "In 2025 the Treasury stopped penny production",
                 "spoken_span": "told the presses to stop", "display_span": "told the presses to stop", "quote": "",
                 "on_screen": False, "fact_ids": ["F02"], "priority": "normal"}]},
            "factcheck.plan": {"plans": [{"id": "C01", "urls": [], "fred": [], "edgar": [], "query": "penny unit cost 2024"},
                                         {"id": "C02", "urls": [], "fred": [], "edgar": [], "query": "penny production ends 2025"}]},
            "factcheck.judge": {"judgements": [
                {"id": "C01", "status": "VERIFIED-PRIMARY", "correct_value": "", "supporting_urls": [MINT_URL],
                 "settle_hosts": [], "risk": "normal", "note": "3.69 cents rounds to almost four"},
                {"id": "C02", "status": "VERIFIED-SECONDARY", "correct_value": "",
                 "supporting_urls": ["https://www.example.org/penny-ends"], "settle_hosts": [], "risk": "normal",
                 "note": "press report"}]},
            "factcheck.fix": {"edits": []},
        }
        if agent in fixed:
            return fixed[agent]
        if agent.startswith("script.ab."):
            return _verdict(agent.endswith(".newfirst"))
        if agent.startswith("script.rubric."):
            return self.rubric
        if agent.startswith("script.lint."):
            return {"fixes": []}
        raise KeyError(agent)

    def structured(self, *, system, prompt, schema, agent, **kw):
        self.calls.append(agent)
        return schema.model_validate(self.answer(agent, prompt))


class ScriptedSearch:
    def ask(self, *, prompt, schema, agent, **kw):
        from studio.script_engine.runtime import Citation
        if agent.startswith("script.research.q"):
            return schema.model_validate({"facts": [
                {"fact": FACTS["facts"][0]["fact"], "quote": FACTS["facts"][0]["quote"], "source_url": MINT_URL,
                 "source_title": "US Mint annual report", "kind": "primary"}]}), [
                Citation(url=MINT_URL, title="US Mint annual report", snippet=FACTS["facts"][0]["quote"])]
        if agent.startswith("factcheck.search."):
            return schema.model_validate({"findings": []}), []
        return None, []


# ---------------------------------------------------------------- sourcing: a scripted Commons / LoC

PICTURES = {  # category -> files (title, colour, photographer); public domain works of the US government
    "Category:United States Mint": [("File:Mint press room.jpg", (150, 120, 90), "Mint staff photographer A"),
                                    ("File:Mint coin press.jpg", (110, 100, 140), "Mint staff photographer B")],
    "Category:Pennies": [("File:Pile of pennies.jpg", (170, 100, 60), "Treasury photographer C"),
                         ("File:Penny on a counter.jpg", (130, 90, 70), "Treasury photographer D")],
    "Category:Zinc": [("File:Zinc ingots.jpg", (120, 130, 135), "Geological Survey photographer E"),
                      ("File:Copper coil.jpg", (180, 110, 60), "Geological Survey photographer F")],
    "Category:Treasury Building": [("File:Treasury Building north face.jpg", (160, 160, 150), "Treasury photographer G"),
                                   ("File:Treasury Building at dusk.jpg", (60, 70, 110), "Treasury photographer H")],
}
NEEDS = """- id: N1
  brief: the United States Mint, where pennies are struck
  entities: [United States Mint]
  beats: [P01]
  max_items: 2
- id: N2
  brief: a pile of pennies
  entities: [Pennies]
  beats: [P01, P03]
  max_items: 2
- id: N3
  brief: zinc and copper, the metals a penny is made of
  entities: [Zinc]
  beats: [P02]
  max_items: 2
- id: N4
  brief: the Treasury Building in Washington
  entities: [Treasury Building]
  beats: [P03]
  max_items: 2
"""


def _jpeg(rgb, w=640, h=427, seed=0) -> bytes:
    from PIL import Image, ImageDraw
    im = Image.new("RGB", (w, h), rgb)
    d = ImageDraw.Draw(im)
    for i in range(12):  # some structure, so the near-duplicate check sees different pictures
        x, y = (i * 53 + seed * 31) % w, (i * 37 + seed * 17) % h
        d.ellipse([x, y, x + 60 + seed * 5, y + 40], fill=tuple((c + 40 * (i % 3)) % 255 for c in rgb))
    b = io.BytesIO()
    im.save(b, "JPEG", quality=70)
    return b.getvalue()


class ScriptedCommons:
    """Answers the Commons and LoC API requests the sourcing stage makes, by their parameters."""

    def __init__(self):
        self.files = {t: (rgb, k, who) for k, fs in enumerate(PICTURES.values()) for t, rgb, who in fs}
        self.urls: dict[str, bytes] = {}

    def _page(self, title: str, i: int) -> dict:
        name = title.split(":", 1)[1].replace(" ", "_")
        url = f"https://upload.wikimedia.org/wikipedia/commons/a/ab/{name}"
        thumb = f"https://upload.wikimedia.org/wikipedia/commons/thumb/a/ab/{name}/640px-{name}"
        rgb, k, who = self.files[title]
        self.urls[thumb] = _jpeg(rgb, seed=i + 3 * k)
        ext = {"LicenseShortName": {"value": "Public domain"}, "License": {"value": "pd"},
               "UsageTerms": {"value": "Public domain"}, "Artist": {"value": who},
               "ImageDescription": {"value": title.split(":", 1)[1].rsplit(".", 1)[0]},
               "DateTimeOriginal": {"value": "2019-05-01"}, "Credit": {"value": "United States Mint"},
               "Copyrighted": {"value": "False"}}
        return {"pageid": 1000 + i, "ns": 6, "title": title,
                "imageinfo": [{"url": url, "descriptionurl": f"https://commons.wikimedia.org/wiki/{title.replace(' ', '_')}",
                               "thumburl": thumb, "thumbwidth": 640, "thumbheight": 427, "width": 3000,
                               "height": 2000, "size": 900000, "mime": "image/jpeg", "extmetadata": ext}]}

    def get_json(self, url, params=None, headers=None):
        p = params or {}
        if "loc.gov" in url:
            return {"results": [], "pagination": {"total": 0}}
        if p.get("list") == "search":  # category search
            text = p.get("srsearch", "").lower()
            hits = [c for c in PICTURES if any(w in text for w in c.split(":", 1)[1].lower().split())]
            return {"query": {"search": [{"ns": 14, "title": c} for c in hits]}}
        if p.get("list") == "categorymembers":  # subcategories
            return {"query": {"categorymembers": []}}
        if p.get("generator") == "categorymembers":
            cat = p.get("gcmtitle", "")
            return {"query": {"pages": [self._page(t, i) for i, (t, *_) in enumerate(PICTURES.get(cat, []))]}}
        if p.get("generator") == "search":
            return {"query": {"pages": []}}
        if p.get("prop") == "revisions":
            titles = p.get("titles", "").split("|")
            return {"query": {"pages": [{"title": t, "revisions": [{"slots": {"main": {
                "content": "{{Information|description=x|author=United States Mint}}\n{{PD-USGov}}"}}}]}
                for t in titles]}}
        if p.get("titles"):
            return {"query": {"pages": [self._page(t, i) for i, t in enumerate(p["titles"].split("|"))
                                        if t in self.files]}}
        raise KeyError(f"unscripted request {url} {p}")

    def get_bytes(self, url, headers=None, max_bytes=None):
        if url in self.urls:
            return self.urls[url]
        name = unquote(url.rsplit("/", 1)[-1])
        for t, (rgb, k, _) in self.files.items():
            if t.split(":", 1)[1].replace(" ", "_") in name:
                return _jpeg(rgb, seed=k)
        raise KeyError(f"unscripted download {url}")

    def post_form(self, url, data, headers=None):
        raise KeyError(url)


# ---------------------------------------------------------------- record

class NetworkDisabled(OSError):
    pass


@contextlib.contextmanager
def no_network():
    """Every socket connect and DNS lookup in this process fails (subprocesses such as ffmpeg are not affected).
    Code that tries a live call while recording or replaying the fixture meets the same refusal both times, so
    the replay is deterministic and nothing can reach a paid API."""
    def refuse(*a, **k):
        raise NetworkDisabled("network disabled (offline e2e fixture)")
    saved = socket.socket.connect, socket.socket.connect_ex, socket.create_connection, socket.getaddrinfo
    socket.socket.connect = socket.socket.connect_ex = refuse
    socket.create_connection = socket.getaddrinfo = refuse
    try:
        yield
    finally:
        socket.socket.connect, socket.socket.connect_ex, socket.create_connection, socket.getaddrinfo = saved


def record(out: Path = HERE) -> None:
    with no_network():
        _record(out)


def _record(out: Path) -> None:
    from studio.factcheck.__main__ import run_gate
    from studio.script_engine.author import ScriptConfig, ScriptStage
    from studio.script_engine.runtime import RecordingLLM, RecordingSearch, Roles, StageLedger
    from studio.sourcing import real_library as RL
    from studio.sourcing.http import CassetteHttp
    from studio.sourcing.sources.loc import LibraryOfCongressSource
    from studio.sourcing.sources.wikimedia import WikimediaSource

    cas, http_dir = out / "cassette", out / "http"
    for d in (cas, http_dir):
        shutil.rmtree(d, ignore_errors=True)
    scratch = out / ".record"
    shutil.rmtree(scratch, ignore_errors=True)
    roles = Roles.from_env(dict(ROLES))
    llm, search = RecordingLLM(ScriptedLLM(), cas), RecordingSearch(ScriptedSearch(), cas)
    no_net = lambda u: (_ for _ in ()).throw(RuntimeError(f"no network while recording: {u}"))
    lg = StageLedger(scratch / "costs.jsonl")
    res = ScriptStage(llm, search, roles, lg, scratch / "story", ScriptConfig(), fetch=no_net,
                      fred=no_net).run(TOPIC, BRIEF)
    assert res["status"] == "READY", res
    rep = run_gate(scratch / "fc", lg, roles, llm, search, script=scratch / "story" / "script_final.txt",
                   display=scratch / "story" / "script_final_display.txt", facts=scratch / "story" / "facts.json")
    assert rep.locked, (rep.status, rep.blockers, rep.incomplete)

    (out / "needs.yaml").write_text(NEEDS)
    commons = ScriptedCommons()
    http = CassetteHttp(http_dir, "record", live=commons)
    stage = RL.RealLibraryStage(http, {"wikimedia": WikimediaSource(), "loc": LibraryOfCongressSource()},
                                workdir=scratch / "real")
    rep = stage.run(RL.load_needs(out / "needs.yaml", []), [], video_id="e2e")
    assert rep.picks, rep.gaps
    shutil.rmtree(scratch)
    print(f"cassette: {len(list(cas.iterdir()))} answers; http: {len(list(http_dir.iterdir()))} responses; "
          f"{len(rep.picks)} pictures picked")


if __name__ == "__main__":
    record()
