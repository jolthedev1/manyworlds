"""Re-source a fixture's real-media beats without voicing or rendering: a cheap way to see what the
sourcing agent picks (and why) after a change to queries, ranking or the editorial layer.

    STUDIO_SOURCING_HTTP=cache STUDIO_SOURCING_CASSETTES=runs/airlines_v3_cassettes \\
      python scripts/source_beats.py fixtures/airlines_v3 --words runs/airlines_v3/videos/biz-0001/work/words.json \\
      --out runs/source_check --compare runs/airlines_v3/videos/biz-0001/work/assets/sourcing
"""

from __future__ import annotations

import argparse
import json
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from studio.backend import make_sourcing_agent, shotlist_from_spans  # noqa: E402
from studio.costlog import CostLog  # noqa: E402
from studio.db import connect  # noqa: E402
from studio.editorial.annotate import annotate  # noqa: E402
from studio.editorial.context import build_story_context  # noqa: E402
from studio.schemas.channel import ChannelBible  # noqa: E402
from studio.schemas.editorial import StoryContext  # noqa: E402
from studio.schemas.shotlist import REAL_MEDIA_TYPES  # noqa: E402
from studio.schemas.voice import DirectedScript, WordAlignment  # noqa: E402
from studio.sourcing.library import MediaLibrary  # noqa: E402


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("fixture", type=Path)
    ap.add_argument("--words", type=Path, required=True, help="a words.json alignment from an earlier run")
    ap.add_argument("--bible", type=Path, default=ROOT / "fixtures" / "channel_business.json")
    ap.add_argument("--out", type=Path, default=ROOT / "runs" / "source_check")
    ap.add_argument("--compare", type=Path, default=None, help="an earlier run's sourcing/ folder")
    ap.add_argument("--beats", default="", help="comma list of beat ids (default: all real-media beats)")
    a = ap.parse_args()
    bible = ChannelBible.model_validate_json(a.bible.read_text())
    script = DirectedScript.model_validate_json((a.fixture / "directed_script.json").read_text())
    al = WordAlignment.model_validate_json(a.words.read_text())
    sl = shotlist_from_spans(json.loads((a.fixture / "beats.json").read_text()), script).resolve_timing(al)
    sf = a.fixture / "story.json"
    story = StoryContext.model_validate_json(sf.read_text()) if sf.exists() else \
        build_story_context(" ".join(ln.text for ln in script.all_lines()), title=script.title)
    sl = annotate(sl, story)
    a.out.mkdir(parents=True, exist_ok=True)
    conn = connect(Path(tempfile.mkdtemp()) / "s.db")
    lib = MediaLibrary(a.out / "library")
    agent, skipped = make_sourcing_agent(bible, script.video_id, a.out, lib, CostLog(conn), vision=True, story=story)
    want = set(filter(None, a.beats.split(",")))
    rows = []
    for b in sl.beats:
        if b.shot.type not in REAL_MEDIA_TYPES or (want and b.id not in want):
            continue
        o = agent.source(b)
        old = None
        if a.compare and (a.compare / f"{b.id}.json").exists():
            old = json.loads((a.compare / f"{b.id}.json").read_text())
        rows.append({"beat": b.id, "words": b.text, "role": o.role, "must_show": o.must_show, "queries": o.queries,
                     "status": o.status, "pick": (o.candidate or {}).get("title"), "depicts": o.depicts, "why": o.why,
                     "reason": o.reason,
                     "before": (old.get("candidate") or {}).get("title") if old else None})
        print(f"{b.id:6} {o.status:8} {o.role or '-':18} {((o.candidate or {}).get('title') or o.reason)[:70]}"
              + (f"\n{'':6} before: {rows[-1]['before'][:70]}" if rows[-1]["before"] else ""), flush=True)
    (a.out / "source_check.json").write_text(json.dumps({"story": story.model_dump(), "skipped": skipped, "beats": rows},
                                                        indent=1))


if __name__ == "__main__":
    main()
