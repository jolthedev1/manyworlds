"""The plates stage: house-style illustration plates for the stretches real pictures cannot cover.

    ... -> sourcing -> plates -> shots -> ...

Why a stage of its own, after sourcing (not more code inside sourcing): it reads sourcing's result (which needs got
a licensed picture, which paragraphs are still bare), it is the only step that may spend on image generation, and
its key is its own, so a rerun of the planner, a new style or a raised cap never re-downloads the archives, and a
send-back to sourcing re-plans the plates around whatever new real pictures came in.

Output: a `PlatesOut`, which is a `SourcingOut` whose manifest and ledger are sourcing's PLUS the plates. The
shot planner and the package stage read that one manifest and ledger (`with_plates`), so a plate is an asset like
any other: a candidate (kind "plate", the planner's `illustration_plate` move) for the lines that had only a type
card, and a rights-ledger entry the package's rights check sees.

Provider (never a hidden paid call):
- STUDIO_PLATES unset (or overrides `provider: none`): a clean no-op; sourcing's manifest passes through.
- STUDIO_PLATES=stub: the local stand-in generator (tests, dry runs, measuring the planner). Its ledger entries are
  `lead` with a review note, so the package stage refuses to publish a cut that shows one.
- STUDIO_PLATES=<STUDIO_IMAGE syntax> (openrouter:<model>, comfyui:<workflow>, fal:<model>): paid, and only with
  a per-run cap, STUDIO_PLATES_USD or overrides `max_usd` (> 0). The cap is set on the run ledger as the
  stage's cap (`costs.jsonl` rows under stage "plates", `status.json` budget summary); every image and the scene
  writer's one model call are logged there, and no call starts that would cross it.

Overrides (`--set plates.<key>=`): provider, max_usd, max_plates (default: one per `every_s`=15 s of narration,
at most 60), scenes (auto | architecture | llm; auto = the model writer only on the paid path), style (default
lamplight-vector, the house illustration style), references (true: the style's reference images go with each
request, for a provider that takes them), library_db (the generated-media collection; default
data/generated_library.db for paid plates, the run's studio.db for stand-ins).
"""
from __future__ import annotations

import dataclasses
import hashlib
import inspect
import json
import os
import shutil
from pathlib import Path

from pydantic import Field

from ..run.contracts import Artifact, SourcingOut
from .scenes import Scene, from_architecture, from_llm, spread

ROOT = Path(__file__).resolve().parents[2]
PAID_PREFIXES = ("openrouter:", "fal:", "comfyui:")
STUB = ("stub", "placeholder")
DEFAULT_STYLE = "lamplight-vector"


class PlatesOut(SourcingOut):
    """Sourcing's manifest and ledger with the plates added (or passed through untouched when there are none)."""
    plates: int = 0
    provider: str = ""
    usd: float = 0.0
    cap_usd: float = 0.0
    sheet: Artifact | None = None
    record: Artifact | None = Field(None, description="plates.json: scene, prompt, seed, model, look per plate")


# ---------------------------------------------------------------- settings

def settings(overrides: dict | None) -> dict:
    ov = overrides or {}
    spec = str(ov.get("provider") or os.environ.get("STUDIO_PLATES") or "").strip()
    if spec.lower() in ("none", "off", "0", "false"):
        spec = ""
    cap = float(ov.get("max_usd") if ov.get("max_usd") is not None else os.environ.get("STUDIO_PLATES_USD") or 0)
    return {"provider": spec, "paid": spec.startswith(PAID_PREFIXES), "cap": cap,
            "style": str(ov.get("style") or DEFAULT_STYLE), "scenes": str(ov.get("scenes") or "auto"),
            "every_s": float(ov.get("every_s") or 15), "max_plates": ov.get("max_plates"),
            "references": bool(ov.get("references", True))}


def make_provider(spec: str, cap: float):
    """The image provider for `spec`; the OpenRouter one is held to the stage's cap, not the process-wide one."""
    if spec in STUB:
        from ..providers.local import PlaceholderImageProvider
        return PlaceholderImageProvider("teal-amber")
    if spec.startswith("openrouter:"):
        from ..providers.openrouter_image import OpenRouterImageProvider
        return OpenRouterImageProvider(spec[len("openrouter:"):], budget_usd=cap)
    from ..providers import image_provider
    return image_provider(spec=spec)


# ---------------------------------------------------------------- the stage

def run_plates(ctx, provider=None, llm=None) -> PlatesOut:
    """`provider` / `llm`: injected in tests; otherwise from the settings."""
    src: SourcingOut | None = ctx.input("sourcing")
    story = ctx.input("story")
    st = settings(ctx.overrides)
    base = _passthrough(src)
    if not st["provider"] and provider is None:
        return PlatesOut(**base, notes=["no plate provider (STUDIO_PLATES unset): sourcing's pictures pass through; "
                                        "set STUDIO_PLATES=stub to measure, or a model with STUDIO_PLATES_USD"])
    if st["paid"] and st["cap"] <= 0 and provider is None:
        return PlatesOut(**base, notes=[f"STUDIO_PLATES={st['provider']} is paid and no cap is set "
                                        "(STUDIO_PLATES_USD or overrides max_usd): no plates, nothing spent"])
    arch, directed = _story(ctx, story)
    if arch is None:
        return PlatesOut(**base, notes=["no v4 architecture.json beside the directed script: nothing to illustrate"])

    from ..art.library import get_style
    card = get_style(st["style"])
    spec = card.illustration
    if spec is None:
        raise ValueError(f"plates: style {card.id} has no illustration recipe")
    if ctx.ledger is not None and st["cap"] > 0:
        ctx.ledger.caps.setdefault("plates", st["cap"])  # the per-run cap, in the run's budget summary
        ctx.record("plates_budget", cap_usd=st["cap"], provider=st["provider"] or getattr(provider, "name", ""))

    rows = json.loads(ctx.path(src.manifest).read_text()) if src is not None and src.manifest is not None else []
    covered_needs = {r.get("need") for r in rows if r.get("need")}
    # a real picture covers the paragraph it was found for, not every one that mentions its subject
    covered_paras = {b for r in rows for b in (r.get("beats") or [])[:2]}
    dur = max((float(s.get("t_end") or 0) for s in directed.get("sentences", [])), default=600.0)
    n = int(st["max_plates"]) if st["max_plates"] is not None else max(4, min(60, round(dur / st["every_s"])))

    scenes: list[Scene] = []
    notes: list[str] = []
    want_llm = st["scenes"] == "llm" or (st["scenes"] == "auto" and st["paid"])
    if want_llm:
        try:
            if llm is None:
                from ..llm import OpenRouterLLM
                llm = OpenRouterLLM(costs=ctx.ledger)
            # the real pictures sit on a few paragraphs; a plate there would only compete with them
            scenes = from_llm(llm, arch, directed, n=n, covered_paras=covered_paras, never=spec.never,
                              cache_dir=ctx.work / "cache", video_id=ctx.run_dir.name,
                              before_call=lambda: _afford(ctx, st, 0.05, spent=0.0))
            notes.append(f"scene writer: {len(scenes)} scenes")
        except Exception as e:  # noqa: BLE001 - the free writer below still has the architecture's pictures
            notes.append(f"scene writer failed ({str(e)[:160]}); the architecture's pictures instead")
    if len(scenes) < n:
        more = from_architecture(arch, directed, covered=covered_needs, never=spec.never)
        scenes += [s for s in more if s.id not in {x.id for x in scenes}]
    scenes = spread(scenes, directed, n)

    prov = provider or make_provider(st["provider"], st["cap"])
    stand_in = getattr(prov, "name", "") == "placeholder"
    out_dir = ctx.work / "plates"
    out_dir.mkdir(parents=True, exist_ok=True)
    lib = _library(ctx, st, stand_in)
    refs = _references(spec) if st["references"] else []
    made, spent, records = [], 0.0, []
    vid = ctx.run_dir.name
    for sc in scenes:
        est = float(prov.estimate_usd(1920, 1080) or 0.0)
        try:
            rec = _draw(prov, sc, spec, out_dir, ctx.work / "cache", refs=[r for r in refs if _ref_fits(r, sc, spec)],
                        before_call=lambda: _afford(ctx, st, est, spent=spent))
        except CapReached as e:
            notes.append(f"{e}: {len(scenes) - len(made)} scene(s) not drawn")
            break
        except Exception as e:  # noqa: BLE001 - one refused or failed image never sinks the others
            notes.append(f"{sc.id}: {type(e).__name__}: {str(e)[:160]}")
            if type(e).__name__ == "BudgetExceeded":
                break
            continue
        if rec["usd"] and ctx.ledger is not None:
            ctx.ledger.log(agent="plates.image", provider=rec["provider"], model=rec["model"], unit="image",
                           quantity=1, usd=rec["usd"], video_id=vid)
        spent += rec["usd"]
        same = lib.used_elsewhere(rec["phash"], vid) if rec["phash"] is not None else []
        if same:
            notes.append(f"{sc.id}: the same picture as {same[0].video_id}/{same[0].beat_id}; not reused across videos")
            continue
        lib.record(channel=card.id, video_id=vid, beat_id=sc.paras[0] if sc.paras else sc.id, path=Path(rec["file"]),
                   kind="still", prompt=rec["prompt"], provider=rec["provider"], model=rec["model"],
                   licence=f"{rec['provider']}/{rec['model']} output (generated, illustrative)",
                   params={"seed": rec["seed"], "style": card.id, "scene": sc.scene, "stand_in": stand_in},
                   phash=rec["phash"])
        made.append(sc)
        records.append({**rec, "id": sc.id, "scene": sc.scene, "paras": sc.paras, "source": sc.source,
                        "why": sc.why, "stand_in": stand_in, "file": Path(rec["file"]).name,
                        "lines": _lines(directed, sc.paras)})
    if not made:
        return PlatesOut(**base, provider=getattr(prov, "name", ""), usd=round(spent, 4), cap_usd=st["cap"],
                         notes=notes + ["no plate was made"])
    return _write(ctx, src, rows, records, card, stand_in, spent, st, notes, prov)


class CapReached(RuntimeError):
    pass


def _afford(ctx, st: dict, est: float, *, spent: float) -> None:
    """Raise CapReached unless a call estimated at `est` fits the stage's per-run cap (the run ledger's spend under
    stage "plates", which also holds earlier attempts of this run). Free providers always fit."""
    if not st["paid"] and est <= 0:
        return
    used = ctx.ledger.spent("plates") if ctx.ledger is not None else spent
    left = st["cap"] - used
    if ctx.ledger is not None:
        left = min(left, ctx.ledger.remaining("plates"))  # and the run's own total cap
    if est > left + 1e-9:
        raise CapReached(f"cap reached (${used:.3f} spent of ${st['cap']:.2f}, ${max(0.0, left):.3f} left in the "
                         f"stage and the run, next call ~${est:.3f})")


def _draw(prov, sc: Scene, spec, out_dir: Path, cache: Path, *, refs: list[Path], before_call=None) -> dict:
    """One plate: the house prompt, the house seed, the provider, the house treatment. Raw outputs are cached by
    (provider, prompt, seed, references), so a rerun never pays for the same picture twice."""
    import cv2
    from ..agents.visual_qc import dhash
    from ..treatment import treat_illustration
    prompt = spec.prompt(sc.scene, quiet_zone=spec.quiet_zone_default, with_references=bool(refs))
    seed = spec.seed_for(0)
    name = getattr(prov, "name", type(prov).__name__)
    key = hashlib.sha256(json.dumps([name, getattr(prov, "model", ""), prompt, seed, [r.name for r in refs]])
                         .encode()).hexdigest()[:20]
    cache.mkdir(parents=True, exist_ok=True)
    meta_f = cache / f"{key}.json"
    if meta_f.exists() and (cache / json.loads(meta_f.read_text())["raw"]).exists():
        meta = json.loads(meta_f.read_text())
        raw, usd = cache / meta["raw"], 0.0
    else:
        kw = {"width": 1920, "height": 1080, "seed": seed, "negative_prompt": ", ".join(spec.negative)}
        params = inspect.signature(prov.generate).parameters
        if refs and "references" in params:
            kw["references"] = [_data_url(r) for r in refs]
        if before_call is not None:  # only a call that will be paid for is checked: a cached picture is free
            before_call()
        g = prov.generate(prompt, cache / f"{key}.png", **kw)
        raw = cache / f"{key}{Path(g.path).suffix}"
        if Path(g.path) != raw:
            shutil.move(str(g.path), raw)
        usd = float(g.cost_usd or 0.0)
        meta = {"raw": raw.name, "provider": g.generation.provider, "model": g.generation.model, "usd": usd,
                "flags": list((g.meta or {}).get("flags") or [])}
        meta_f.write_text(json.dumps(meta))
    img = cv2.imread(str(raw))
    if img is None:
        raise ValueError(f"unreadable image from {name}")
    img = cv2.resize(img, (1920, 1080), interpolation=cv2.INTER_AREA) if img.shape[:2] != (1080, 1920) else img
    graded, look = treat_illustration(img, spec, seed=seed)
    f = out_dir / f"plate_{sc.id}.jpg"
    cv2.imwrite(str(f), graded, [cv2.IMWRITE_JPEG_QUALITY, 94])
    return {"file": str(f), "prompt": prompt, "seed": seed, "provider": meta["provider"], "model": meta["model"],
            "usd": usd, "flags": meta.get("flags", []), "look": look, "phash": dhash(graded),
            "references": [r.name for r in refs]}


def _write(ctx, src, rows, records, card, stand_in, spent, st, notes, prov) -> PlatesOut:
    from ..plate_depth import LAYERS, _digest
    from ..schemas.ledger import LedgerEntry, LicenseType
    out_dir = ctx.work / "plates"
    vid = ctx.run_dir.name
    real_root = ctx.path(src.manifest).parent if src is not None and src.manifest is not None else None
    merged = []
    for r in rows:  # sourcing's picks, their files reached from here
        merged.append({**r, "file": os.path.relpath(real_root / r["file"], ctx.work)})
    for rec in records:
        merged.append({"id": f"plate:{rec['id']}", "kind": "plate", "file": f"plates/{rec['file']}",
                       "shows": rec["scene"], "why": rec["why"], "beats": rec["paras"], "lines": rec.get("lines", ""),
                       "license_type": "generated",
                       "license": f"{rec['provider']}/{rec['model']} output (generated, illustrative)",
                       "credit": "Illustration: Line Item", "provider": rec["provider"], "model": rec["model"],
                       "seed": rec["seed"], "style": card.id, "illustrative": True, "stand_in": stand_in,
                       "resolution": [1920, 1080]})
    man = ctx.work / "manifest.json"
    man.write_text(json.dumps(merged, indent=2))
    entries = json.loads(ctx.path(src.ledger).read_text()) if src is not None and src.ledger is not None else []
    for rec in records:
        f = out_dir / rec["file"]
        common = dict(video_id=vid, beat_id=rec["paras"][0] if rec["paras"] else None, source_name=rec["provider"],
                      license_type=LicenseType.generated, provider=rec["provider"],
                      license_detail=f"{rec['provider']}/{rec['model']} output (generated, illustrative; house style "
                                     f"{card.id}, seed {rec['seed']})",
                      restrictions=list(rec.get("flags") or []),
                      license_status="lead" if stand_in else "confirmed",
                      review_note=("a STAND-IN from the stub provider: never publish a cut that shows it" if stand_in
                                   else "generated illustration: no real person, brand or event depicted"))
        e = LedgerEntry(id=f"{vid}-plate-{rec['id']}", asset_uri=rec["file"],
                        notes=f"plate: {rec['scene'][:160]}", **common)
        entries.append(e.model_dump(mode="json"))
        # the renderer's depth layers of this plate (plate_depth.split_plate names them by content): same picture
        stem = f"{f.stem}-{_digest(f)}"
        for j, ext in [(0, "jpg")] + [(k, "png") for k in range(1, LAYERS)]:
            d = LedgerEntry(id=f"{vid}-plate-{rec['id']}-d{j}", asset_uri=f"{stem}.d{j}.{ext}",
                            notes=f"depth layer {j} of {rec['file']}", **common)
            entries.append(d.model_dump(mode="json"))
    led = ctx.work / "ledger_draft.json"
    led.write_text(json.dumps(entries, indent=2))
    credits = ""
    if src is not None and src.root and (ctx.run_dir / src.root / "credits_draft.txt").exists():
        credits = (ctx.run_dir / src.root / "credits_draft.txt").read_text().rstrip() + "\n\n"
    credits += ("Illustrations: made for this video in the house style (AI-assisted, "
                f"{', '.join(sorted({r['model'] for r in records}))}); they show no real person, brand or event.\n")
    (ctx.work / "credits_draft.txt").write_text(credits)
    rec_f = ctx.work / "plates.json"
    rec_f.write_text(json.dumps({"provider": getattr(prov, "name", ""), "style": card.id, "usd": round(spent, 4),
                                 "cap_usd": st["cap"], "plates": records}, indent=1, default=str))
    sheet = _sheet([out_dir / r["file"] for r in records], [r["id"] for r in records], ctx.work / "plates_sheet.jpg")
    looks_off = [r["id"] for r in records if not (r.get("look") or {}).get("ok", True)]
    if looks_off:
        notes.append(f"outside the house look range after treatment: {', '.join(looks_off[:8])}")
    pass_notes = list(src.notes) if src is not None else []
    return PlatesOut(manifest=ctx.artifact(man), ledger=ctx.artifact(led), root=str(ctx.work.relative_to(ctx.run_dir))
                     if ctx.work.is_relative_to(ctx.run_dir) else str(ctx.work),
                     picks=(src.picks if src is not None else 0) + len(records), gaps=src.gaps if src is not None else 0,
                     plates=len(records), provider=getattr(prov, "name", ""), usd=round(spent, 4), cap_usd=st["cap"],
                     sheet=ctx.artifact(sheet) if sheet else None, record=ctx.artifact(rec_f),
                     notes=[f"{len(records)} plate(s) ({'STAND-INS' if stand_in else getattr(prov, 'name', '')}): "
                            f"${spent:.3f} on pictures this attempt; the stage's run total "
                            f"${ctx.ledger.spent('plates') if ctx.ledger is not None else spent:.3f} of "
                            f"${st['cap']:.2f}"] + notes[:20] + pass_notes[:5])


# ---------------------------------------------------------------- helpers

def _lines(directed: dict, paras: list[str], limit: int = 600) -> str:
    """The narration the plate was drawn for: its caption carries it, so the planner places the plate on those
    lines rather than on the first line that shares a word with the scene (live take: all eight plates landed in
    the first two minutes)."""
    want = set(paras)
    text = " ".join(str(s.get("vo") or "") for s in directed.get("sentences", [])
                    if (s.get("beat") or str(s.get("id", "")).split(".")[0]) in want)
    return text[:limit]


def _passthrough(src: SourcingOut | None) -> dict:
    if src is None:
        return {}
    return {k: getattr(src, k) for k in ("manifest", "ledger", "root", "picks", "gaps")}


def _story(ctx, story):
    if story is None or getattr(story, "directed", None) is None:
        return None, None
    dpath = ctx.path(story.directed)
    apath = dpath.parent / "architecture.json"
    if not apath.is_file():
        return None, None
    return json.loads(apath.read_text()), json.loads(dpath.read_text())


def _library(ctx, st: dict, stand_in: bool):
    """The studio's generated-media collection (originality across videos); stand-ins stay in the run's own db."""
    from ..db import connect
    from ..generated_library import GeneratedLibrary
    db = (ctx.overrides or {}).get("library_db") or os.environ.get("STUDIO_GENERATED_DB")
    if not db:
        db = ctx.run_dir / "studio.db" if stand_in else ROOT / "data" / "generated_library.db"
    return GeneratedLibrary(connect(Path(db)))


def _references(spec) -> list[Path]:
    return [ROOT / r.path for r in spec.references if (ROOT / r.path).is_file()]


def _ref_fits(path: Path, sc: Scene, spec) -> bool:
    """At most ONE reference per plate: one whose set pieces the scene already has, else the first default one.
    Two defaults carried their rooms into every scene (salad_back, first live take: the airport-gate reference put
    lounge seats and an airliner's nose into a tank farm and a trading pit)."""
    s = sc.scene.lower()
    fits = [r for r in spec.references if any(w.lower() in s for w in r.shows)]
    pick = fits[:1] or [r for r in spec.references if r.default][:1]
    return any(str(path).endswith(r.path) for r in pick)


def _data_url(path: Path) -> str:
    import base64
    mime = "image/png" if path.suffix.lower() == ".png" else "image/jpeg"
    return f"data:{mime};base64,{base64.b64encode(path.read_bytes()).decode()}"


def _sheet(files: list[Path], labels: list[str], out: Path) -> Path | None:
    """A contact sheet of the plates, 4 across, labelled with their ids."""
    from PIL import Image, ImageDraw
    if not files:
        return None
    w, h, cols = 480, 270, 4
    rows = (len(files) + cols - 1) // cols
    sheet = Image.new("RGB", (cols * w, rows * (h + 24)), (20, 22, 30))
    d = ImageDraw.Draw(sheet)
    for k, (f, lab) in enumerate(zip(files, labels, strict=True)):
        with Image.open(f) as im:
            sheet.paste(im.convert("RGB").resize((w, h)), ((k % cols) * w, (k // cols) * (h + 24)))
        d.text(((k % cols) * w + 6, (k // cols) * (h + 24) + h + 5), lab[:60], fill=(230, 220, 200))
    sheet.save(out, quality=88)
    return out


def with_plates(ctx):
    """The context a downstream stage (shots, package) runs with: when the plates stage made plates, its manifest
    and ledger (sourcing's plus the plates) stand in for sourcing's. A run without plates is unchanged."""
    pl = ctx.input("plates") if hasattr(ctx, "input") else (ctx.inputs or {}).get("plates")
    if pl is None or getattr(pl, "manifest", None) is None or not getattr(pl, "plates", 0):
        return ctx
    return dataclasses.replace(ctx, inputs={**ctx.inputs, "sourcing": pl})
