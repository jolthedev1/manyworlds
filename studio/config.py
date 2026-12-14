"""Settings for running the studio on its own machine.

Every setting is an environment variable. On the owner's machine they live in a `.env` file at the repo root
(git-ignored; `.env.example` lists them, with no values). `load_env()` reads it once at start-up and never
overrides a variable that is already set, so a shell export or a deployment's secret store always wins.

A key whose value is the literal `proxy-injected` is supplied by a network proxy that adds the real
credential to each request (the cloud environment this was built in); anywhere else it must be the real key.
"""

from __future__ import annotations

import os
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PROXY = "proxy-injected"


def parse_env(text: str) -> dict[str, str]:
    """KEY=VALUE lines; '#' comments, blank lines, optional 'export ' and matching quotes."""
    out: dict[str, str] = {}
    for raw in text.splitlines():
        line = raw.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        if line.startswith("export "):
            line = line[7:].lstrip()
        k, v = line.split("=", 1)
        k, v = k.strip(), v.strip()
        if len(v) >= 2 and v[0] == v[-1] and v[0] in "'\"":
            v = v[1:-1]
        elif " #" in v:  # trailing comment on an unquoted value
            v = v.split(" #", 1)[0].rstrip()
        if k.replace("_", "").isalnum():
            out[k] = v
    return out


def load_env(path: Path | None = None) -> list[str]:
    """Load `.env` (STUDIO_ENV_FILE moves it) into os.environ without overriding; return the names set."""
    p = Path(path or os.environ.get("STUDIO_ENV_FILE") or ROOT / ".env")
    if not p.is_file():
        return []
    set_now = []
    for k, v in parse_env(p.read_text()).items():
        if k not in os.environ:
            os.environ[k] = v
            set_now.append(k)
    return set_now


def key_state(name: str) -> str:
    """'set' | 'proxy' (injected by the network) | 'missing'."""
    v = os.environ.get(name, "")
    if not v:
        return "missing"
    return "proxy" if v == PROXY else "set"
