"""python -m studio.script_engine --dossier DOSSIER.md --out DIR [--old OLD_FINAL.txt] [--config run_config.json]

run_config.json (all optional): prior (the angle a previous script took), topic, market (the saturation check:
what already exists on YouTube), visual_brief (the spine the treatment wants), budget_usd, models.

Runs the writers' room end to end on OpenRouter (the key is injected by the network proxy). Stages already
in DIR/state/ are reused, so an interrupted run resumes without paying twice.
"""

from __future__ import annotations

import argparse
import json
import logging
from pathlib import Path

from ..llm import OpenRouterLLM
from .engine import EngineConfig, Ledger, ScriptEngine


def main(argv=None) -> None:
    ap = argparse.ArgumentParser(prog="studio.script_engine")
    ap.add_argument("--dossier", required=True, type=Path)
    ap.add_argument("--out", required=True, type=Path)
    ap.add_argument("--old", type=Path, help="a previous final.txt for the blind A/B")
    ap.add_argument("--prior", default="", help="the angle a previous script took")
    ap.add_argument("--topic", default="")
    ap.add_argument("--channel", type=Path, default=Path("fixtures/channel_business.json"))
    ap.add_argument("--budget", type=float, default=6.0)
    ap.add_argument("--rounds", type=int, default=3)
    ap.add_argument("--angles", type=int, default=12)
    ap.add_argument("--models", type=Path, help="JSON file overriding EngineConfig.models")
    ap.add_argument("--config", type=Path, help="run_config.json: prior, topic, market, visual_brief, budget_usd, models")
    a = ap.parse_args(argv)
    rc = json.loads(a.config.read_text()) if a.config else {}
    budget = float(rc.get("budget_usd", a.budget))
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(name)s %(message)s")

    voice, channel = "", ""
    if a.channel.exists():
        from ..schemas.channel import ChannelBible
        from ..writing.lab import voice_brief
        bible = ChannelBible.model_validate(json.loads(a.channel.read_text()))
        voice = voice_brief(bible)
        channel = f"THE CHANNEL\n{bible.name}: {bible.niche}. {bible.angle}"
    cfg = EngineConfig(out_dir=a.out, budget_usd=budget, panel_rounds=a.rounds, n_angles=a.angles, voice=voice,
                       channel=channel, market=rc.get("market", ""), visual_brief=rc.get("visual_brief", ""))
    for k in ("pass_effort", "writer_effort", "panel_rounds", "hook_options", "n_angles", "max_rewrites"):
        if k in rc:
            setattr(cfg, k, rc[k])
    cfg.models.update(rc.get("models", {}))
    if a.models:
        cfg.models.update(json.loads(a.models.read_text()))
    ledger = Ledger(a.out / "costs.jsonl", budget)
    eng = ScriptEngine(OpenRouterLLM(costs=ledger), cfg, ledger=ledger)
    res = eng.run(a.dossier.read_text(), prior_angle=rc.get("prior", a.prior),
                  old_script=a.old.read_text() if a.old else None, topic=rc.get("topic", a.topic))
    print(f"done: {len(res['final'].split())} words, ${res['cost']:.2f}; see {a.out}/README.md")
    if res.get("ab"):
        print(f"A/B: new {res['ab'].wins_new} : old {res['ab'].wins_old}")


if __name__ == "__main__":
    main()
