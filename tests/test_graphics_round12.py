"""Round 12 (kit-fix3's census of ep01): the Money Pipe's exits stay once shown (u047 join_drop, u049 re-entry on
"vault"), an unnamed part's ripple keeps whole frames from a word land (u059 door on the thread's frame), and a lone
portrait is centred (u001 lopsided)."""
from __future__ import annotations

from types import SimpleNamespace as NS

from studio.planner.plan import keep_pipe_exits, pipe_changes
from studio.schemas.graphics import MoneyPipeProps


def _pipe(fr, st, **kw):
    return NS(component="money_pipe", props={"from_state": fr, "state": st, **kw}, syncs=[], start=0.0, end=4.0)


def test_the_exits_stay_once_shown_and_never_enter_again():
    u046 = _pipe("S2", "S2", exits=True)
    u047 = _pipe("S2", "S2")
    other = NS(component="", props={}, syncs=[], start=0.0, end=1.0)
    u049 = _pipe("S2", "S3")
    u050 = _pipe("S3", "S4")
    before = _pipe("S1", "S2")
    shots = [before, u046, u047, other, u049, u050]
    assert keep_pipe_exits(shots) == 2
    assert "exits" not in before.props and u046.props["exits"] is True
    assert u047.props["exits"] == "shown" and u049.props["exits"] == "shown" and "exits" not in u050.props
    # nothing enters: u047 keeps them, u049 plays only the box (was: exits on "vault")
    assert "exits" not in pipe_changes(u047.props) and "exits" not in pipe_changes(u049.props)
    assert "box" in pipe_changes(u049.props)
    MoneyPipeProps(**{k: v for k, v in u049.props.items()})   # the schema takes 'shown'


def test_a_rippled_part_keeps_whole_frames_from_a_word_land(monkeypatch):
    """ep01 u059: the thread landed on its word at t=266.963, the door rippled from the state's land at 266.97: the
    same frame (22). The door now lands RIPPLE_F frames after."""
    from studio.planner import plan as P
    from studio.schemas import diagram_layout as L
    monkeypatch.setattr(P, "build_captions", lambda inp: [])
    s = NS(component="money_pipe", start=266.23, end=281.76,
           props={"from_state": "S4", "state": "S5", "accent": "thread"},
           syncs=[{"event": "land", "target": None, "t": 266.97},
                  {"event": "land", "target": "thread", "t": 266.963}])
    P.name_pipe_lands(NS(), [s])
    fr = {y["target"]: round(y["t"] * 30) for y in s.syncs if y["event"] == "land"}
    assert fr["door"] - fr["thread"] >= L.RIPPLE_F
    lands = sorted(v for k, v in fr.items() if k)
    assert all(b - a >= L.RIPPLE_F for a, b in zip(lands, lands[1:]))


def test_a_lone_portrait_is_centred():
    import inspect
    from studio.planner import moves
    src = inspect.getsource(moves)
    assert '"position": "center", "treatment": "bw"' in src and '"position": "left", "treatment": "bw"' not in src
