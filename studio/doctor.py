"""Is this machine ready to make a video? `python -m studio.doctor [--live] [--json]`

Checks tools, keys, providers, media sources and spending caps, and says what each missing piece costs
(a blocker, or which part of the video gets worse). `--live` also makes one free request per service
(no generation, no spend): OpenRouter's key endpoint, a one-word search per media source.

Exit code 1 when a blocker is found, so a scheduler can refuse to start a run on a broken machine.
"""

from __future__ import annotations

import argparse
import json
import os
import shutil
import subprocess
from dataclasses import asdict, dataclass

from .config import ROOT, key_state, load_env

OK, WARN, FAIL = "ok", "warn", "fail"
CONTEMPORARY_SOURCES = {"pixabay", "pexels", "storyblocks", "pond5", "shutterstock", "getty", "openverse"}


@dataclass
class Check:
    area: str
    name: str
    status: str
    detail: str
    fix: str = ""


def _tool(name: str, why: str, fix: str) -> Check:
    path = shutil.which(name)
    return Check("tools", name, OK if path else FAIL, path or f"not on PATH ({why})", "" if path else fix)


def check_tools() -> list[Check]:
    out = [_tool("ffmpeg", "audio, clips, frames", "install ffmpeg"),
           _tool("ffprobe", "media durations", "install ffmpeg"),
           _tool("node", "the Remotion renderer", "install Node 20+")]
    nm = ROOT / "renderer" / "node_modules"
    out.append(Check("tools", "renderer deps", OK if nm.is_dir() else FAIL,
                     "installed" if nm.is_dir() else "renderer/node_modules missing", "" if nm.is_dir() else "cd renderer && npm ci"))
    from .parallax import DA3, depth_model
    depth = depth_model()
    if depth is not None and depth.is_file():
        best = depth == DA3 or "da3" in depth.name.lower()
        out.append(Check("tools", "depth model", OK if best else WARN, f"data/{depth.name}",
                         "" if best else "sharper 2.5D: python -m studio.parallax fetch (DA3 Mono-Large, Apache-2.0)"))
    else:
        out.append(Check("tools", "depth model", WARN, "missing: parallax moves fall back to flat pans",
                         "python -m studio.parallax fetch (DA3 Mono-Large, Apache-2.0, ~690 MB)"))
    from .mechanism.render import available as mech_ok
    out.append(Check("tools", "mechanism kit (Manim)", OK if mech_ok() else WARN,
                     "manim importable" if mech_ok() else "missing: the director cannot use mechanism beats",
                     "" if mech_ok() else "apt install libpango1.0-dev libcairo2-dev; pip install -e '.[mechanism]'"))
    for mod, why in (("cv2", "parallax, frame checks"), ("numpy", "everything"), ("pydantic", "schemas")):
        try:
            __import__(mod)
            out.append(Check("tools", f"python:{mod}", OK, "importable"))
        except ImportError:
            out.append(Check("tools", f"python:{mod}", FAIL, f"missing ({why})", "pip install -e '.[dev]'"))
    return out


def _key(area: str, name: str, var: str, *, needed: bool, missing_means: str, fix: str) -> Check:
    st = key_state(var)
    if st == "set":
        return Check(area, name, OK, f"{var} set")
    if st == "proxy":
        return Check(area, name, OK if os.environ.get("HTTPS_PROXY") else FAIL,
                     f"{var} supplied by the network proxy" if os.environ.get("HTTPS_PROXY")
                     else f"{var}='proxy-injected' but no proxy here: put the real key in .env", fix)
    return Check(area, name, FAIL if needed else WARN, f"{var} not set: {missing_means}", fix)


def check_models() -> list[Check]:
    prov = os.environ.get("STUDIO_LLM_PROVIDER", "anthropic")
    out = []
    if prov == "openrouter":
        out.append(_key("models", "llm (openrouter)", "OPENROUTER_API_KEY", needed=True,
                        missing_means="no director, writers' room, sourcing queries or vision judging",
                        fix="add OPENROUTER_API_KEY to .env (openrouter.ai → Keys)"))
    else:
        has = key_state("ANTHROPIC_API_KEY") != "missing" or key_state("ANTHROPIC_AUTH_TOKEN") != "missing" \
            or (os.path.expanduser("~/.config/anthropic") and os.path.isdir(os.path.expanduser("~/.config/anthropic")))
        out.append(Check("models", "llm (anthropic)", OK if has else FAIL,
                         "credentials found" if has else "no ANTHROPIC_API_KEY and no `ant auth login` profile",
                         "" if has else "ant auth login, or ANTHROPIC_API_KEY in .env; or STUDIO_LLM_PROVIDER=openrouter"))
    cap = os.environ.get("STUDIO_LLM_BUDGET_USD")
    out.append(Check("spending", "llm cap per run", OK if cap else WARN,
                     f"${cap} per run" if cap else "no cap: model spend per run is unbounded",
                     "" if cap else "set STUDIO_LLM_BUDGET_USD (e.g. 2)"))
    img_cap = os.environ.get("STUDIO_IMAGE_BUDGET_USD", "0")
    out.append(Check("spending", "image cap", OK, f"${img_cap} per run" + (" (paid image generation refused)" if img_cap in ("0", "0.0") else "")))
    return out


def check_voice() -> list[Check]:
    tts = os.environ.get("STUDIO_TTS") or ("fish" if os.environ.get("FISH_API_KEY") else "espeak")
    if tts == "fish":
        v = os.environ.get("FISH_VOICE_ID")
        return [_key("voice", "tts (fish)", "FISH_API_KEY", needed=True, missing_means="no narration",
                     fix="add FISH_API_KEY to .env"),
                Check("voice", "narrator voice", OK if v else WARN,
                      f"FISH_VOICE_ID set (model {os.environ.get('FISH_MODEL', 's3-pro')}, speed {os.environ.get('FISH_SPEED', '1.0')})"
                      if v else "FISH_VOICE_ID not set: narration refuses to run unless the bible names a voice",
                      "" if v else "set FISH_VOICE_ID to the channel's Fish voice (docs/research/VOICE.md)")]
    return [Check("voice", f"tts ({tts})", WARN if tts == "espeak" else OK,
                  "espeak is a robotic test voice, not for publishing" if tts == "espeak" else f"STUDIO_TTS={tts}",
                  "add FISH_API_KEY to .env" if tts == "espeak" else "")]


def check_pictures() -> list[Check]:
    out = []
    img = os.environ.get("STUDIO_IMAGE", "placeholder")
    out.append(Check("pictures", "image generator", WARN if img == "placeholder" else OK,
                     "placeholder: a beat with no real media and no chart fails QC (stand-ins never ship)"
                     if img == "placeholder" else f"STUDIO_IMAGE={img}",
                     "fine while real footage covers every beat; otherwise choose a generator (paid: ask first)"
                     if img == "placeholder" else ""))
    from .sourcing.sources import sources_from_env
    sources, skipped = sources_from_env()
    out.append(Check("pictures", "media sources", OK if sources else FAIL,
                     ", ".join(s.name for s in sources) or "none usable",
                     "" if sources else "set STUDIO_MEDIA_SOURCES (e.g. pixabay,openverse,wikimedia,nasa)"))
    for name, why in skipped.items():
        out.append(Check("pictures", f"source:{name}", WARN, why))
    names = {s.name for s in sources}
    modern = names & CONTEMPORARY_SOURCES
    inbox_has = any((ROOT / "inbox").glob("*/handoff.jsonl")) if (ROOT / "inbox").is_dir() else False
    out.append(Check("pictures", "contemporary footage", OK if modern else WARN,
                     f"from {', '.join(sorted(modern))}" if modern else
                     "no contemporary stock source: the free archives are mostly historical, so modern scenes "
                     "(today's airports, offices, products) will often find nothing" + (" (own downloads in inbox/)" if inbox_has else ""),
                     "" if modern else "add PIXABAY_API_KEY (free) and/or your own Storyblocks downloads (docs/STORYBLOCKS_LANE_B.md)"))
    if "wikimedia" in names:
        c = os.environ.get("STUDIO_HTTP_CONTACT")
        out.append(Check("pictures", "wikimedia contact", OK if c else WARN,
                         "set (sent to Wikimedia hosts only)" if c else "no contact: Wikimedia rate-limits anonymous robots hard",
                         "" if c else "set STUDIO_HTTP_CONTACT to an email you read"))
    inbox = ROOT / "inbox"
    out.append(Check("pictures", "licensed-footage inbox", OK,
                     f"{inbox} (drop your own Storyblocks downloads per docs/STORYBLOCKS_LANE_B.md)"))
    return out


def live_checks() -> list[Check]:
    """One free request per service. Never generates anything."""
    from .sourcing.http import LiveHttp
    out = []
    http = LiveHttp()
    if os.environ.get("STUDIO_LLM_PROVIDER") == "openrouter":
        try:
            d = http.get_json("https://openrouter.ai/api/v1/key",
                              headers={"Authorization": f"Bearer {os.environ.get('OPENROUTER_API_KEY', 'proxy-injected')}"})
            data = d.get("data", d)
            left = data.get("limit_remaining")
            out.append(Check("live", "openrouter key", OK, "key accepted" + (f"; ${left:.2f} left on its limit" if isinstance(left, (int, float)) else "")))
        except Exception as e:  # noqa: BLE001
            out.append(Check("live", "openrouter key", FAIL, f"rejected or unreachable: {str(e)[:100]}", "check OPENROUTER_API_KEY"))
    if os.environ.get("FISH_API_KEY") or os.environ.get("STUDIO_TTS") == "fish":
        try:  # the account balance: free, and proves the key works without synthesizing anything
            d = http.get_json("https://api.fish.audio/wallet/self/api-credit",
                              headers={"Authorization": f"Bearer {os.environ.get('FISH_API_KEY', 'proxy-injected')}"})
            credit = float(d.get("credit") or d.get("available_credit") or 0)
            out.append(Check("live", "fish key", OK if credit > 0.5 else WARN, f"key accepted; ${credit:.2f} credit"
                             + ("" if credit > 0.5 else " (top up before a long video)")))
        except Exception as e:  # noqa: BLE001
            out.append(Check("live", "fish key", FAIL, f"rejected or unreachable: {str(e)[:100]}", "check FISH_API_KEY"))
    from .sourcing.models import MediaKind
    from .sourcing.sources import sources_from_env
    for s in sources_from_env()[0]:
        kind = s.kinds[0] if s.kinds else MediaKind.photo
        try:
            n = len(s.search(http, "airport", kind, 3))
            out.append(Check("live", f"search:{s.name}", OK if n else WARN, f"{n} results for 'airport'"))
        except Exception as e:  # noqa: BLE001
            out.append(Check("live", f"search:{s.name}", WARN, f"failed: {str(e)[:100]}"))
    try:
        v = subprocess.run(["node", "--version"], capture_output=True, text=True, timeout=10,
                           check=False).stdout.strip()
        out.append(Check("live", "node version", OK if v and int(v.lstrip("v").split(".")[0]) >= 18 else WARN, v or "unknown"))
    except Exception as e:  # noqa: BLE001
        out.append(Check("live", "node version", WARN, str(e)[:80]))
    return out


def diagnose(live: bool = False) -> list[Check]:
    checks = check_tools() + check_models() + check_voice() + check_pictures()
    return checks + (live_checks() if live else [])


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--live", action="store_true", help="one free request per service")
    ap.add_argument("--json", action="store_true")
    a = ap.parse_args(argv)
    loaded = load_env()
    checks = diagnose(a.live)
    if a.json:
        print(json.dumps({"env_loaded": loaded, "checks": [asdict(c) for c in checks]}, indent=1))
    else:
        if loaded:
            print(f".env: loaded {len(loaded)} setting(s)")
        mark = {OK: "  ok ", WARN: " warn", FAIL: " FAIL"}
        for c in checks:
            print(f"{mark[c.status]}  {c.area:9} {c.name:24} {c.detail}" + (f"\n{'':40}→ {c.fix}" if c.fix and c.status != OK else ""))
        fails = sum(c.status == FAIL for c in checks)
        print(f"\n{fails} blocker(s), {sum(c.status == WARN for c in checks)} warning(s)")
    return 1 if any(c.status == FAIL for c in checks) else 0


if __name__ == "__main__":
    raise SystemExit(main())
