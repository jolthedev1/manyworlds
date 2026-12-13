"""v1.4 custom LoRA capability: rights-gated datasets, captions, curation, training plans behind an
approval gate, synthetic bootstrap, evaluation, registry, and image direction using the adapter."""

from __future__ import annotations

import json
import zipfile

import cv2
import numpy as np
import pytest

from studio.art.library import get_style
from studio.lora import captions, dataset, evaluate, synthetic, train
from studio.lora.registry import Registry
from studio.schemas.lora import (Adapter, AdapterKind, AdapterStatus, DataSource, Dataset, EvalReport)


def _img(path, seed, look="ink", size=900):
    """Two clearly different 'looks': ink = cream paper, dark strokes, red accent; neon = dark ground,
    saturated cyan/magenta fills. Content (shape layout) varies with the seed."""
    rng = np.random.default_rng(seed)
    if look == "ink":
        img = np.full((size, size, 3), (214, 232, 241), np.uint8)
        for _ in range(14):
            p1 = tuple(int(x) for x in rng.integers(0, size, 2))
            p2 = tuple(int(x) for x in rng.integers(0, size, 2))
            cv2.line(img, p1, p2, (25, 27, 29), int(rng.integers(2, 6)))
        cv2.circle(img, tuple(int(x) for x in rng.integers(100, size - 100, 2)), int(rng.integers(40, 160)), (45, 65, 194), -1)
        noise = rng.normal(0, 6, img.shape)
        img = np.clip(img + noise, 0, 255).astype(np.uint8)
    else:
        img = np.full((size, size, 3), (30, 12, 18), np.uint8)
        for _ in range(6):
            c = tuple(int(x) for x in rng.integers(100, size - 100, 2))
            cv2.circle(img, c, int(rng.integers(40, 200)), (255, 230, 0) if rng.random() > 0.5 else (200, 0, 255), -1)
        img = cv2.GaussianBlur(img, (0, 0), 3)
    cv2.imwrite(str(path), img)
    return path


SUBJ = ["fox", "ship", "chef", "tower", "bicycle", "market", "robot", "lighthouse"]


def _dataset(tmp_path, n=8) -> Dataset:
    ds = Dataset(id="ink-style", property_id="ledger-tales", style_id="editorial-ink", kind=AdapterKind.style,
                 trigger="mwink style")
    for k in range(n):
        dataset.ingest(ds, _img(tmp_path / f"i{k}.png", k), source=DataSource.generated,
                       generator="fal-ai/qwen-image-edit-2511", rights_note="bootstrap from owned refs",
                       tags={"subject": SUBJ[k % len(SUBJ)], "setting": ["night", "dawn"][k % 2],
                             "composition": ["wide", "close"][k // 4 % 2]}, approved=True)
    return ds


def test_ingest_enforces_training_rights_quality_and_duplicates(tmp_path):
    ds = _dataset(tmp_path, 3)
    assert all(i.trainable for i in ds.items)
    stock = dataset.ingest(ds, _img(tmp_path / "s.png", 50), source=DataSource.stock)
    ccby = dataset.ingest(ds, _img(tmp_path / "c.png", 51), source=DataSource.cc_by)
    comm = dataset.ingest(ds, _img(tmp_path / "m.png", 52), source=DataSource.commissioned, rights_note="invoice 12")
    comm_ok = dataset.ingest(ds, _img(tmp_path / "m2.png", 53), source=DataSource.commissioned,
                             rights_note="contract MW-7 grants ML training rights")
    gen = dataset.ingest(ds, _img(tmp_path / "g.png", 54), source=DataSource.generated)
    small = dataset.ingest(ds, _img(tmp_path / "t.png", 55, size=400), source=DataSource.owned)
    dup = dataset.ingest(ds, tmp_path / "i0.png", source=DataSource.owned)
    assert "no training right" in stock.rejected_reason and "review" in ccby.rejected_reason
    assert "training grant" in comm.rejected_reason and comm_ok.trainable
    assert "generator" in gen.rejected_reason and "too small" in small.rejected_reason
    assert "duplicate" in dup.rejected_reason
    # generator terms: Recraft forbids training on outputs; unresearched generators need a recorded review
    rec = dataset.ingest(ds, _img(tmp_path / "r.png", 56), source=DataSource.generated, generator="fal-ai/recraft/v3")
    sd = dataset.ingest(ds, _img(tmp_path / "sd.png", 57), source=DataSource.generated,
                        generator="fal-ai/bytedance/seedream/v4.5/edit")
    sd_ok = dataset.ingest(ds, _img(tmp_path / "sd2.png", 58), source=DataSource.generated,
                           generator="fal-ai/bytedance/seedream/v4.5/edit", rights_note="legal review 2026-12: allowed")
    assert "forbid" in rec.rejected_reason and "not cleared" in sd.rejected_reason and sd_ok.trainable


def test_captions_describe_content_and_bind_the_look_to_the_trigger(tmp_path):
    ds = _dataset(tmp_path, 2)
    ds.items[0].caption = "a fox in watercolour and ink, muted palette, in a misty forest, mwink style"
    captions.caption_dataset(ds, get_style("editorial-ink"))
    c0, c1 = ds.items[0].caption, ds.items[1].caption
    assert "watercolour" not in c0 and "ink" not in c0.replace("mwink", "") and "palette" not in c0
    assert c0.endswith("mwink style") and c0.count("mwink") == 1 and "fox" in c0 and "forest" in c0
    assert c1.startswith(SUBJ[1]) and c1.endswith("mwink style")
    ch = Dataset(id="hero", property_id="p", kind=AdapterKind.character, trigger="mwbeck")
    dataset.ingest(ch, _img(tmp_path / "h.png", 9), source=DataSource.owned, approved=True,
                   tags={"subject": "waving", "setting": "a harbour"})
    captions.caption_dataset(ch)
    assert ch.items[0].caption.startswith("mwbeck, waving")


def test_curation_prefers_variety_and_reports_imbalance(tmp_path):
    ds = _dataset(tmp_path, 8)
    for k in range(5):  # five more of the same subject
        dataset.ingest(ds, _img(tmp_path / f"x{k}.png", 100 + k), source=DataSource.owned, approved=True,
                       tags={"subject": "fox", "setting": "night", "composition": "wide"})
    rep = dataset.balance_report(ds)
    assert any("subject 'fox'" in a for a in rep["advice"]) and any("more approved images" in a for a in rep["advice"])
    picked = dataset.curate(ds, 6)
    assert len(picked) == 6 and len({i.tags["subject"] for i in picked}) >= 5


def test_training_plan_package_and_approval_gate(tmp_path, monkeypatch):
    ds = _dataset(tmp_path, 8)
    captions.caption_dataset(ds, get_style("editorial-ink"))
    cfg = train.plan_training(ds)
    assert cfg.base_model == "qwen-image-2512" and cfg.steps >= 1000 and cfg.est_usd > 0 and cfg.trigger == "mwink style"
    assert abs(cfg.est_usd - 0.95 * cfg.steps / 1000) < 0.01  # Qwen-Image-2512 trainer v2
    with pytest.raises(ValueError, match="commercially eligible"):  # [dev] weights: not portable
        train.plan_training(ds, base="flux-2-dev", hosted_only=False)
    assert "fal-hosted" in train.plan_training(ds, base="flux-2-dev").licence_note
    z = train.package_dataset(ds, tmp_path / "ds.zip")
    names = zipfile.ZipFile(z).namelist()
    assert len(names) == 16 and "000.txt" in names and "mwink style" in zipfile.ZipFile(z).read("000.txt").decode()
    assert 'trigger_word: "mwink style"' in train.ai_toolkit_config(cfg, "/data/ink", "ink-v1")
    monkeypatch.delenv("STUDIO_ALLOW_TRAINING", raising=False)
    with pytest.raises(train.NeedsApproval, match="disabled"):
        train.submit(cfg, "https://x/ds.zip", approval=None)
    monkeypatch.setenv("STUDIO_ALLOW_TRAINING", "1")
    with pytest.raises(train.NeedsApproval, match="no recorded approval"):
        train.submit(cfg, "https://x/ds.zip", approval=None)
    small = train.Approval(approved_by="owner", max_usd=0.5, scope="test", date="2026-12-12")
    with pytest.raises(train.NeedsApproval, match="exceed"):
        train.submit(cfg, "https://x/ds.zip", approval=small)

    class Fake:
        def __init__(self):
            self.calls = []

        def subscribe(self, endpoint, arguments):
            self.calls.append((endpoint, arguments))
            return {"diffusers_lora_file": {"url": "https://cdn/x.safetensors"}}
    f = Fake()
    ok = train.Approval(approved_by="owner", max_usd=20.0, scope="ink style experiment", date="2026-12-12")
    out = train.submit(cfg, "https://x/ds.zip", approval=ok, client=f)
    assert f.calls[0][0] == cfg.trainer and f.calls[0][1]["is_style"] and out["diffusers_lora_file"]["url"]


def test_synthetic_bootstrap_plans_varied_reference_conditioned_renders():
    card = get_style("editorial-ink")
    with pytest.raises(ValueError):
        synthetic.bootstrap_plan(card, AdapterKind.style, ["a", "b"])
    plan = synthetic.bootstrap_plan(card, AdapterKind.style, ["r1", "r2", "r3", "r4", "r5"], keep=20)
    assert len(plan.requests) == 50 and plan.est_usd > 0
    subjects = [r.arguments["_tags"]["subject"] for r in plan.requests]
    assert len(set(subjects[:12])) == 12  # every subject before any repeats
    assert all(r.arguments.get("image_urls") for r in plan.requests)
    assert all(r.endpoint == "fal-ai/qwen-image-edit-2511" for r in plan.requests)  # training-safe generator
    assert plan.requests[0].arguments["image_urls"] != plan.requests[1].arguments["image_urls"]  # rotated refs
    ch = synthetic.bootstrap_plan(card, AdapterKind.character, ["r1", "r2", "r3"], character="a stout baker", keep=10)
    assert all("stout baker" in r.prompt for r in ch.requests)


def _adapter(**kw):
    cfg = train.TrainingConfig(base_model="qwen-image-2512", trainer="t", inference_endpoint="fal-ai/qwen-image-2512/lora",
                               kind=AdapterKind.style, trigger="mwink style", steps=1500, est_usd=6.5, est_minutes=18)
    d = dict(id="ledger-tales-style-ink", property_id="ledger-tales", style_id="editorial-ink", kind=AdapterKind.style,
             trigger="mwink style", base_model="qwen-image-2512", inference_endpoint=cfg.inference_endpoint,
             dataset_id="ink-style", config=cfg)
    d.update(kw)
    return Adapter(**d)


def test_evaluation_scores_style_detects_memorisation_and_picks_a_scale(tmp_path):
    ds = _dataset(tmp_path, 8)
    refs = [it.path for it in ds.items[:4]]
    suite = evaluate.eval_suite(ds, n=6)
    assert len(suite) == 6 and all(p.held_out and "mwink style" in p.prompt for p in suite)
    samples = []
    for k, ep in enumerate(suite):  # scale 0.8: on-style new images; 0.4: off-style; 1.2: copies of training images
        samples.append((ep, 0.8, str(_img(tmp_path / f"on{k}.png", 300 + k, "ink"))))
        samples.append((ep, 0.4, str(_img(tmp_path / f"off{k}.png", 400 + k, "neon"))))
        samples.append((ep, 1.2, ds.items[k].path))
    rep = evaluate.score(_adapter(), ds, samples, refs)
    on = [s.style_score for s in rep.samples if s.scale == 0.8]
    off = [s.style_score for s in rep.samples if s.scale == 0.4]
    assert min(on) > max(off)
    assert all(s.memorized for s in rep.samples if s.scale == 1.2)
    assert rep.best_scale == 0.8 and rep.passed and any("no vision judge" in n for n in rep.notes)
    assert evaluate.style_band(refs) < min(on)


def test_registry_versions_promotes_only_on_passing_eval_and_rolls_back(tmp_path):
    reg = Registry(tmp_path / "registry.json")
    v1 = reg.add(_adapter(weights_url="https://cdn/v1.safetensors"))
    with pytest.raises(ValueError, match="eval not passed"):
        reg.promote(v1.ref)
    v1.eval = EvalReport(adapter_id=v1.ref, passed=True, best_scale=0.9)
    reg.promote(v1.ref)
    assert reg.active_for("editorial-ink").ref == "ledger-tales-style-ink@v1" and v1.recommended_scale == 0.9
    v2 = reg.add(_adapter(weights_url="https://cdn/v2.safetensors"))
    assert v2.version == 2 and v2.parent == v1.ref
    reg.promote(v2.ref, override_by="art director")
    assert v1.status == AdapterStatus.retired and "art director" in v2.notes
    reg.save()
    again = Registry(tmp_path / "registry.json")
    assert again.active_for("editorial-ink").version == 2
    assert again.rollback("ledger-tales-style-ink").version == 1
    with pytest.raises(ValueError, match="credentials"):
        _adapter(weights_url="https://cdn/x.safetensors?token=abc")


def test_image_direction_uses_the_active_adapter(tmp_path, conn):
    from studio.agents.assets import AssetContext, produce_assets
    from studio.agents.router import route
    from studio.art.brief import ImageBrief
    from studio.art.prompts import compile_request
    from studio.costlog import CostLog
    from studio.jobqueue import JobQueue
    from studio.ledger import RightsLedger
    from studio.providers.local import PlaceholderImageProvider

    from .conftest import make_alignment, make_shotlist
    from .test_judges_render import BIBLE
    card = get_style("editorial-ink")
    ad = _adapter(weights_url="https://cdn/v1.safetensors", recommended_scale=0.9, status=AdapterStatus.active)
    brief = ImageBrief(beat_id="b", communicates="x", why_image="y", subject="a lender at a desk", environment="a bank")
    req = compile_request(brief, card, "bulk_still", adapter=ad)
    assert req.endpoint == ad.inference_endpoint and req.prompt.startswith("mwink style, a lender at a desk")
    assert req.arguments["loras"] == [{"path": "https://cdn/v1.safetensors", "scale": 0.9}]
    assert card.recipe.style_prefix[:30] not in req.prompt  # the adapter carries the look
    assert compile_request(brief, card, "i2v", adapter=ad, source_image="s.png").endpoint != ad.inference_endpoint
    sl = make_shotlist(types=("ai_still", "ai_still", "ai_still")).resolve_timing(make_alignment())
    plan = route(sl, budget_usd=5, still_usd=0.0, i2v_usd_per_s=0, i2v_available=False)
    ctx = AssetContext(video_id="v1", shotlist=sl, bible=BIBLE, workdir=tmp_path / "w", images=PlaceholderImageProvider(),
                       video=None, ledger=RightsLedger(conn), costs=CostLog(conn), libraries=[], style=card, adapter=ad)
    filled = produce_assets(ctx, plan, JobQueue(conn))
    used = [b.asset.generation.params.get("adapter") for b in filled.beats if b.asset.generation]
    assert "ledger-tales-style-ink@v1" in used


def test_lean_experiment_explains_v14_and_fits_the_owner_budget():
    from studio.lora import experiment
    old = experiment.v14_s1()
    assert old.est_usd == 15.42 and round(sum(experiment.V14_PROGRAMME.values()), 2) == 63.96
    plans = experiment.lean()
    e1 = plans[0]
    assert e1.id == "E1" and e1.when == "now" and 2.0 <= e1.est_usd <= 4.0 and e1.cap_usd <= 5
    assert all(p.est_usd <= p.cap_usd for p in plans)
    assert all(p.when != "now" for p in plans[1:])  # later steps only when a gate calls for them
    items = " ".join(line.item for line in e1.lines)
    assert "1250 steps" in items and "checkpoints" in items and "flux-2-klein-4b" in items
    assert "Edit-2511" in items  # reference-conditioning baseline is in the comparison
    assert experiment.hosted_e1().est_usd > e1.est_usd  # eval renders on the paid-for pod are the saving


def test_base_selection_ranks_by_quality_not_licence():
    first, chal, why = train.select_base("paper cutout")
    assert first == "qwen-image-2512" and chal == "flux-2-klein-4b" and "quality" in why
    assert train.select_base("photoreal documentary")[0] == "z-image"
    assert train.select_base("anything", kind="video")[0] == "wan-2.2"
    # a hosted-only base is eligible when the adapter needn't be portable
    first, _, _ = train.select_base("photoreal", require_portable=False)
    assert first in ("z-image", "flux-2-dev")


def test_ai_toolkit_config_uses_hub_repo_and_caching():
    cfg = train.TrainingConfig(base_model="qwen-image-2512", trainer="ai-toolkit", inference_endpoint="x",
                               kind="style", trigger="mwink", steps=1250, rank=16, learning_rate=1e-4,
                               caption_dropout=0.0, est_usd=1.0, est_minutes=46, licence_note="Apache")
    y = train.ai_toolkit_config(cfg, "/data", "ink")
    assert "Qwen/Qwen-Image-2512" in y and "cache_text_embeddings: true" in y and "cache_latents_to_disk: true" in y
