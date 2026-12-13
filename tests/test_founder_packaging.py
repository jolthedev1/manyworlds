from pathlib import Path

import numpy as np
from PIL import Image

from studio import founder, packaging
from studio.schemas.property import PropertyBrief
from studio.schemas.style import ConsistencyMechanism as C
from studio.llm import FakeLLM

LEDGER = PropertyBrief(id="ledger-tales", name="Ledger Tales", premise="Witty histories of how money, banks and airlines work",
                       subjects=["airlines", "banking"], formats=["long-form explainer"], tone=["wry", "witty"],
                       recurring_characters=["a stout accountant narrator"], videos_per_month=8,
                       must_not_resemble=["Some Channel"])
FIELD = PropertyBrief(id="field-notes", name="Field Notes", premise="Documentary reports on real places and industries",
                      formats=["documentary"], subjects=["ports"], videos_per_month=4)


def test_founder_picks_a_fitting_look_and_plans_consistency_proportionately(tmp_path):
    led = founder.found(LEDGER)
    assert led.style_id == "editorial-ink" and led.caption_preset == "editorial"
    assert [a.kind.value for a in led.adapters] == ["style", "character"]  # volume + a recurring character
    assert led.adapters[0].trigger.endswith("_style") and led.adapters[0].base_model == "qwen-image-2512"
    assert any("E1" in d and "$5" in d and "quality" in d for d in led.open_decisions) and any("Some Channel" in d for d in led.open_decisions)
    doc = founder.found(FIELD)
    assert doc.style_id == "cinematic-documentary" and doc.adapters == []
    assert doc.consistency == [C.prompt_recipe, C.post_process]
    p = founder.save(led, tmp_path)
    assert founder.load("ledger-tales", tmp_path) == led and p.exists()
    hinted = founder.found(FIELD.model_copy(update={"style_hint": "paper-cutout"}))
    assert hinted.style_id == "paper-cutout"


def test_founder_with_a_model_argues_the_choice_and_records_distinctiveness():
    llm = FakeLLM({"founder": [{"style_id": "paper-cutout", "why": "tactile, ownable",
                               "recurring_elements": ["ledger-paper margins"],
                               "distinctiveness": ["unlike Some Channel: paper craft, not flat vector"],
                               "thumbnail_rules": ["one paper object, big"]}]})
    ident = founder.found(LEDGER, llm=llm)
    assert ident.style_id == "paper-cutout" and ident.style_why == "tactile, ownable"
    assert not any("Some Channel" in d for d in ident.open_decisions)
    assert "one paper object, big" in ident.packaging.rules


def _busy_image(path: Path):
    rng = np.random.default_rng(1)
    a = np.full((720, 1280, 3), 200, np.uint8)
    a[300:, :] = rng.integers(0, 255, (420, 1280, 3), dtype=np.uint8)  # busy lower half, calm sky
    Image.fromarray(a).save(path)
    return path


def test_thumbnail_puts_text_in_the_calm_region_and_passes_phone_size_qc(tmp_path):
    g = founder.found(LEDGER).packaging
    img = _busy_image(tmp_path / "hero.jpg")
    vs = packaging.variants(img, "Airlines Lose Money", g, tmp_path / "t", alt_texts=["Who Pays?"])
    assert len(vs) == 3 and vs[0].side != vs[1].side
    for m in vs:
        assert m.text_box[1] < 300 * 0.6 and not m.font_substituted  # in the sky, vendored font
        assert m.line_px * packaging.PREVIEW_W / packaging.W >= packaging.MIN_PREVIEW_LINE_PX
        assert not [i for i in packaging.qc_thumbnail(m, g) if i.severity.value in ("major", "blocker")]


def test_thumbnail_qc_flags_wordy_tiny_low_contrast_and_stand_in(tmp_path):
    g = founder.found(FIELD).packaging
    m = packaging.render_thumbnail(None, "Why every airline you know is quietly losing money", g, tmp_path / "x.jpg")
    checks = {i.check: i.severity.value for i in packaging.qc_thumbnail(m, g)}
    assert checks["thumb.words"] == "major" and checks["thumb.stand_in"] == "blocker"
    bad = m.model_copy(update={"line_px": 40, "ground_under_text": "#EEEEEE", "text_box": (900, 600, 1270, 700)})
    checks = {i.check for i in packaging.qc_thumbnail(bad, g)}
    assert {"thumb.legibility", "thumb.contrast", "thumb.timestamp"} <= checks
    assert packaging.font_file("Georgia, serif")[0].endswith("gelasio-latin-700-normal.woff2")
    assert packaging.font_file("'Nope Sans', serif")[1] is True
