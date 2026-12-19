"""Money Pipe cameras keep the accented part in the shot (studio/planner/framing.py pipe_cam).

Was: S1 "machine" with the card accented framed the card wholly off the left edge (cam 1079, 335, 1.322), so the
sentence's subject was not on screen. Every pipe_cam now keeps its accent wholly inside the title-safe area after the
beat camera's push, and still cuts no node.

No node may sit under the caption band or the chrome either (`clash`): ep01 set "Premier" and CAYMAN CO. under the
caption (u062, u063), NEW PROGRAM under "by Line Item" (u062) and DEVALUE against the chapter tag (u063, u098, u101).
"""
from __future__ import annotations

import re
from pathlib import Path

from studio.planner.framing import (BEAT_PUSH, CROP_OK, DEFAULT_ACCENT, FOCUS_ON, PIPE_BOXES, PIPE_STATE_ADDS, SAFE,
                                    CAPTION_TOP, CHROME, accent_element, accent_safe, clash, cut, pipe_cam, pushed, to_screen,
                                    visible)

ROOT = Path(__file__).resolve().parent.parent
PIPE_TSX = ROOT / "renderer/src/kit/stage/MoneyPipe.tsx"
ACCENTS = [None, "card", "partner", "flights", "reservoir", "seal", "outlet", "box", "valve", "ledger", "thread", "door",
           "dial", "gauge", "exit:0", "exit:3", "ownership"]


def test_every_state_and_accent_keeps_the_accent_title_safe_and_cuts_nothing():
    n = 0
    for state in PIPE_STATE_ADDS:
        if state == "S7":
            assert pipe_cam({"state": state}) is None   # the copies scene has its own pull-back
            continue
        for focus in [None, "all"] + list(FOCUS_ON):
            for accent in ACCENTS:
                for exits in (False, True):
                    props = {"state": state, "exits": exits, **({"focus": focus} if focus else {}),
                             **({"accent": accent} if accent else {})}
                    for key in ("focus", "from_focus"):
                        cam = pipe_cam(props, focus_key=key)
                        vis = visible(state, exits=exits)
                        nodes = [e for e in vis if e not in CROP_OK]
                        assert not cut(cam, nodes), (props, key, cam)
                        assert not clash(cam, nodes), (props, key, cam, clash(cam, nodes))
                        acc = accent_element(props, state)
                        if acc and acc in vis:
                            box = pushed(to_screen(PIPE_BOXES[acc], cam))
                            assert accent_safe(cam, acc), (props, key, cam, acc, [round(v) for v in box], SAFE)
                        n += 1
    assert n > 2000


def test_the_card_accent_is_in_the_machine_shot():
    cam = pipe_cam({"state": "S1", "accent": "card"})
    x0, _, x1, _ = pushed(to_screen(PIPE_BOXES["card"], cam))
    assert SAFE[0] <= x0 < x1 <= SAFE[2], cam
    # an accent already in the shot keeps the tight frame
    assert pipe_cam({"state": "S1", "accent": "reservoir"})[2] >= 1.3


def test_bounds_and_defaults_mirror_the_renderer():
    src = PIPE_TSX.read_text()
    card_x = float(re.search(r"card: \{x: (\d+), y:", src).group(1))
    assert PIPE_BOXES["card"][0] == card_x - 100 and PIPE_BOXES["card"][2] == card_x + 100
    gauge = re.search(r"<rect x=\{tank\.x - (\d+)\} y=\{tank\.y \+ 70\} width=\{tank\.w \+ (\d+)\}", src)
    tank_x, tank_w = 845, 230
    assert PIPE_BOXES["gauge"][0] <= tank_x - int(gauge.group(1)) + 1
    assert PIPE_BOXES["gauge"][2] >= tank_x - int(gauge.group(1)) + tank_w + int(gauge.group(2)) - 1
    js = dict(re.findall(r"(S\d): '(\w+)'", src[src.index("DEFAULT_ACCENT"):src.index("export const PIPE_LABELS")]))
    assert js == DEFAULT_ACCENT
    assert BEAT_PUSH[0] >= 1.045


def test_no_node_under_the_caption_or_the_chrome():
    # ep01's pipe scenes (focus, accent) that set words under the caption pill or the chrome
    shots = [{"state": "S6", "from_state": "S5", "focus": "dial", "accent": "dial"},
             {"state": "S6", "focus": "reservoir", "accent": "reservoir"},
             {"state": "S6", "focus": "reservoir", "accent": "outlet"},
             {"state": "S9", "from_state": "S8", "focus": "gauge", "accent": "gauge"},
             {"state": "S4", "focus": "valve", "accent": "valve"}]
    for props in shots:
        cam = pipe_cam(props)
        for e in visible(props["state"]):
            if e in CROP_OK:
                continue
            b = pushed(to_screen(PIPE_BOXES[e], cam))
            if b[2] <= 0 or b[0] >= 1920 or b[3] <= 0 or b[1] >= 1080:
                continue        # wholly out of frame
            assert b[3] <= CAPTION_TOP + 0.5, (props, e, cam, [round(v) for v in b])
            for c in CHROME:
                assert b[2] <= c[0] or b[0] >= c[2] or b[3] <= c[1] or b[1] >= c[3], (props, e, cam, c)
