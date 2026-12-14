"""A script line's SHOW cue reaches its beats without overwriting a split line's per-beat direction."""
import studio.agents.director as director
from studio.backend import carry_cues
from tests.test_sourcing import mixed_shotlist


def test_split_line_keeps_each_beats_own_direction(monkeypatch):
    sl = mixed_shotlist(["stock", "stock", "stock", "stock"])
    sl.beats[0].shot.prompt_or_query, sl.beats[0].shot.search = "", []  # undirected: takes the line's cue
    sl.beats[1].shot.prompt_or_query = "runway approach lights at dusk"
    monkeypatch.setattr(director, "line_ranges", lambda script: [(0, 11, "hangar with covered jet engines"),
                                                                 (12, 15, "a boardroom table")])
    carry_cues(sl, script=None)
    cues = [b.visual_cue for b in sl.beats]
    assert cues[0] == "hangar with covered jet engines"
    assert cues[1] == "runway approach lights at dusk" and cues[2] == "q"  # their own direction, not the line's
    assert cues[3] == "a boardroom table"  # a line with one beat: its cue is that beat's picture
