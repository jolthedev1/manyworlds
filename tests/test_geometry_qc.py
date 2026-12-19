"""Text geometry QC (studio/editorial/geometry_qc.py) on geometry sidecars shaped like renderer/geometry_qc.mjs output."""
from __future__ import annotations

from pathlib import Path

from studio.editorial.geometry_qc import frame_findings, geometry_findings, sample_frames

ROOT = Path(__file__).resolve().parents[1]
CANVAS = {"el": 0, "name": "div#remotion-canvas", "kind": "box", "role": "graphic", "box": [0, 0, 1920, 1080], "area": 1}


def beat(bid="u001", comp="spine_diagram", start=0, dur=200, props=None):
    return {"id": bid, "kind": "graphic", "start_frame": start, "duration_frames": dur,
            "graphic": {"component": comp, "props": props or {}}}


def text(i, s, box, role="graphic", **kw):
    return {"id": i, "text": s, "role": role, "name": "text", "svg": True, "px": 50, "opacity": 1, "box": box,
            "n": len(s.replace(" ", "")), "g": s.replace(" ", ""), **kw}


def back(t, on, idx, strong=None):
    return {"text": t, "on": on, "glyphs": len(idx), "chars": "", "first": idx[0], "idx": idx,
            "strong": idx if strong is None else strong}


def checks(found):
    return {(f.check, f.severity) for f in found}


def run(geo, b=None, **kw):
    return frame_findings(b or beat(), geo, 120, fps=30, **kw)


# ---- the "$USPENDED" stamp: a word wider than its plate (its S and D sit on the ground and the flow line)

def test_stamp_word_wider_than_its_plate_is_flagged():
    plate_fill = {"el": 1, "name": "rect@suspension", "kind": "fill", "role": "graphic", "box": [832, 297, 1190, 433],
                  "area": 0.023}
    plate_border = {**plate_fill, "kind": "stroke", "sw": 6.9}
    geo = {"texts": [text(0, "SUSPENDED", [816, 309, 1207, 426])], "occluders": [CANVAS, plate_fill, plate_border],
           "hits": [], "backs": [back(0, 0, [0, 8]), back(0, 1, list(range(9))), back(0, 2, [0])]}
    f = [x for x in run(geo) if x.check == "text_overhang"]
    assert len(f) == 1 and f[0].severity == "major" and f[0].data["glyphs"] == "SD"
    assert f[0].data["send_back_to"] == "shots" and "plate" in f[0].fix


def test_word_wholly_on_its_plate_is_clean():
    plate = {"el": 1, "name": "rect@friday", "kind": "fill", "role": "graphic", "box": [250, 730, 540, 860], "area": 0.02}
    border = {**plate, "kind": "stroke", "sw": 6}
    geo = {"texts": [text(0, "FRIDAYS", [256, 747, 531, 846])], "occluders": [plate, border], "hits": [],
           "backs": [back(0, 0, list(range(7))), back(0, 1, [0], strong=[0])]}
    assert run(geo) == []  # its own plate's border under a glyph is the plate, not a crossing line


# ---- crossings: a line drawn over glyphs; a line under glyphs with nothing between

def test_dotted_line_drawn_over_a_stamp_is_crossed():
    line = {"el": 3, "name": "path@collateral", "kind": "stroke", "dash": "2px, 14px", "sw": 7.8, "role": "graphic",
            "box": [700, 380, 1300, 410], "area": 0.009}
    geo = {"texts": [text(0, "SUSPENDED", [816, 309, 1207, 426])], "occluders": [CANVAS, line],
           "hits": [{"text": 0, "by": 1, "glyphs": 4, "chars": "SPEN", "first": 2, "idx": [2, 3, 4, 5]}],
           "backs": [back(0, 0, list(range(9)))]}
    f = run(geo)
    assert ("text_crossed", "major") in checks(f)
    assert "dotted" in f[0].detail and "SPEN" in f[0].detail


def test_line_under_glyphs_without_a_plate_is_crossed_but_a_veil_is_not():
    line = {"el": 2, "name": "path@cash", "kind": "stroke", "sw": 5.2, "role": "graphic", "box": [560, 470, 860, 490],
            "area": 0.003}
    veil = {"el": 3, "name": "div", "kind": "box", "role": "graphic", "box": [0, 0, 1920, 1080], "area": 1}
    geo = {"texts": [text(0, "RECEIPTS", [625, 455, 785, 501])], "occluders": [CANVAS, line, veil],
           "hits": [{"text": 0, "by": 2, "glyphs": 8, "chars": "RECEIPTS", "first": 0, "idx": list(range(8))}],
           "backs": [back(0, 0, list(range(8))), back(0, 1, [1, 2], strong=[1])]}
    f = run(geo)
    assert checks(f) == {("text_crossed", "major")}
    assert "running under" in f[0].detail
    # one sample grazing a line is not enough
    geo["backs"][1]["strong"] = []
    assert run(geo) == []


def test_a_mark_drawn_over_glyphs_is_crossed():
    stamp = {"el": 2, "name": "rect@suspension", "kind": "fill", "role": "graphic", "box": [800, 450, 1250, 600],
             "area": 0.03}
    geo = {"texts": [text(0, "HAUPT", [924, 490, 1098, 548])], "occluders": [CANVAS, stamp],
           "hits": [{"text": 0, "by": 1, "glyphs": 5, "chars": "HAUPT", "first": 0, "idx": list(range(5))}],
           "backs": [back(0, 0, list(range(5)))]}
    assert checks(run(geo)) == {("text_crossed", "major")}


# ---- overlaps

def test_another_label_over_a_label_is_an_overlap_but_an_echo_is_not():
    other = {"el": 2, "name": "text@amex", "kind": "text", "text": "RECEIPTS", "role": "graphic",
             "box": [900, 480, 1100, 530], "area": 0.005}
    echo = {"el": 3, "name": "textpath", "kind": "text", "text": "HAUPT", "role": "graphic",
            "box": [920, 488, 1100, 550], "area": 0.005}
    geo = {"texts": [text(0, "HAUPT", [924, 490, 1098, 548])], "occluders": [CANVAS, other, echo],
           "hits": [{"text": 0, "by": 1, "glyphs": 3, "chars": "AUP", "first": 1, "idx": [1, 2, 3]},
                    {"text": 0, "by": 2, "glyphs": 5, "chars": "HAUPT", "first": 0, "idx": list(range(5))}],
           "backs": [back(0, 0, list(range(5)))]}
    f = run(geo)
    assert checks(f) == {("text_overlap", "major")}
    assert '"RECEIPTS"' in f[0].detail


def test_caption_overlaps_are_left_to_layout_qc():
    cap = {"el": 2, "name": "span", "kind": "text", "text": "pound,", "role": "caption", "box": [900, 900, 1200, 970],
           "area": 0.01}
    geo = {"texts": [text(0, "$40M", [300, 300, 1800, 980]), text(1, "pound,", [900, 900, 1200, 970], role="caption")],
           "occluders": [CANVAS, cap], "hits": [{"text": 0, "by": 1, "glyphs": 1, "chars": "0", "first": 2, "idx": [2]}],
           "backs": [back(0, 0, [0, 1, 2, 3])]}
    # no overlap or crossing from the caption's own glyphs (layout_qc's); a label under the pill is under_chrome's
    assert [f.check for f in run(geo)] in ([], ["under_chrome"])


# ---- edges, clips, sizes of boxes

def test_text_cut_by_the_frame_edge_and_text_near_it():
    geo = {"texts": [text(0, "$40M", [-86, 231, 1866, 982], offframe="$", offframe_n=1),
                     text(1, "8,043", [1104, 326, 1905, 658])], "occluders": [], "hits": [], "backs": []}
    f = run(geo, beat(comp="hero_number"))
    assert ("text_off_frame", "major") in checks(f) and ("text_unsafe", "minor") in checks(f)
    off = next(x for x in f if x.check == "text_off_frame")
    assert off.data["glyphs"] == "$" and "zoom" in off.fix


def test_partial_clip_is_flagged_a_text_not_yet_revealed_is_not():
    geo = {"texts": [text(0, "LINE ITEM", [1490, 40, 1650, 200], clipped="LI", clipped_n=2),
                     text(1, "4,000,000", [1015, 420, 1868, 639], clipped="4,000,000", clipped_n=9)],
           "occluders": [], "hits": [], "backs": []}
    f = run(geo)
    assert [(x.check, x.data["text"]) for x in f] == [("text_clipped", "LINE ITEM")]


def test_unsettled_frames_judge_no_edges_and_downgrade_overlaps():
    other = {"el": 2, "name": "text", "kind": "text", "text": "B", "role": "graphic", "box": [0, 0, 10, 10], "area": 0}
    geo = {"texts": [text(0, "ALLIED", [-90, 537, 100, 597], offframe="ALL", offframe_n=3)],
           "occluders": [CANVAS, other], "hits": [{"text": 0, "by": 1, "glyphs": 1, "chars": "D", "first": 5, "idx": [5]}],
           "backs": []}
    f = run(geo, settled=False)
    assert checks(f) == {("text_overlap", "minor")} and "mid-build" in f[0].detail


def test_truncated_and_overflowing_text():
    props = {"line": "The Exchange that suspended their broker has helped build the thing that broke it.",
             "quote": "An authored ending that trails off into a pause…"}
    geo = {"texts": [text(0, "The Exchange that suspended their…", [100, 100, 900, 160], svg=False),
                     text(1, "An authored ending that trails off into a pause…", [100, 200, 900, 260], svg=False),
                     text(2, "Newspapers, 1957", [380, 740, 730, 790], svg=False,
                          overflow={"ellipsis": False, "sw": 1943, "cw": 1920, "sh": 1093, "ch": 1080}),
                     text(3, "A long label", [100, 300, 400, 340], svg=False,
                          overflow={"ellipsis": True, "sw": 420, "cw": 300, "sh": 40, "ch": 40})],
           "occluders": [], "hits": [], "backs": []}
    f = run(geo, beat(props=props))
    got = sorted((x.check, x.data["text"][:12]) for x in f)
    assert got == [("text_truncated", "A long label"), ("text_truncated", "The Exchange")]


def test_a_short_label_cut_with_an_ellipsis_is_truncated_a_quote_is_not():
    geo = {"texts": [text(0, "Floor of the New York Stock…", [63, 393, 610, 723], svg=False),
                     text(1, "“and the banks would defer their claims...", [700, 450, 1200, 640], svg=False),
                     text(2, "The Exchange that suspended their broker has helped build the thing…", [40, 400, 600, 700])],
           "occluders": [], "hits": [], "backs": []}
    f = run(geo, beat(comp="photo_prop"))
    assert [(x.check, x.data["text"][:5]) for x in f] == [("text_truncated", "Floor")]


def test_a_doc_quote_tail_ending_on_its_elision_is_not_a_cut_label():
    # e2e golden: DocQuote sets the highlight and its short tail as separate runs; the tail ends on the quote's '…'
    props = {"text": "The company said the oil was 3.69 cents\u2026", "source": "The Wall Street Journal"}
    geo = {"texts": [text(0, "was 3.69 cents\u2026", [400, 500, 800, 560], svg=False),
                     text(1, "Floor of the New York Stock\u2026", [63, 700, 610, 760], svg=False)],
           "occluders": [], "hits": [], "backs": []}
    f = run(geo, beat(comp="doc_quote", props=props))
    assert [(x.check, x.data["text"][:5]) for x in f] == [("text_truncated", "Floor")]
    # mid-build, the quote's leading elision is a run of its own (u017, u042): it strips to nothing
    lead = {"texts": [text(0, "\u2026", [400, 500, 430, 560], svg=False)], "occluders": [], "hits": [], "backs": []}
    assert run(lead, beat(comp="doc_quote", props={"text": "\u2026after these houses violated the rule."})) == []


def test_faded_text_is_not_judged():
    geo = {"texts": [text(0, "ALLIED", [-90, 537, 100, 597], offframe="ALL", offframe_n=3, opacity=0.1)],
           "occluders": [], "hits": [], "backs": []}
    assert run(geo) == []


# ---- the plan-level pass

def test_geometry_findings_maps_frames_to_beats_and_dedupes():
    plan = {"fps": 30, "width": 1920, "height": 1080,
            "beats": [beat("u001", start=0, dur=200), beat("u002", "hero_number", start=200, dur=100)]}
    off = {"texts": [text(0, "$8M", [-96, 44, 1859, 1016], offframe="$", offframe_n=1)], "occluders": [], "hits": [],
           "backs": []}
    side = {"width": 1920, "height": 1080, "frames": {"260": off, "270": off, "120": {"texts": []}},
            "errors": {"150": "boom"}}
    f = geometry_findings(plan, side)
    assert [(x.check, x.beat) for x in f if x.severity == "major"] == [("text_off_frame", "u002")]
    assert any(x.check == "geometry_probe" for x in f)


def test_sample_frames_entrances_and_busy_components_twice():
    plan = {"fps": 30, "beats": [beat("u001", "spine_diagram", 0, 200), beat("u002", "hero_number", 200, 100),
                                 {"id": "u003", "kind": "image", "start_frame": 300, "duration_frames": 90}]}
    fr = sample_frames(plan)
    assert sorted(set(fr.values())) == ["u001", "u002"]
    # every graphic beat: its entrance (cut +1, +6) and its settled frame; a busy one also mid-build
    # ... and a beat after another its join: the outgoing frame before its cut and its cut (cut_qc.join_findings)
    # ... and its last frame (an exit; a camera still travelling at the next cut)
    assert list(fr.values()).count("u001") == 4 and list(fr.values()).count("u002") == 6
    assert {1, 6, 199, 200, 201, 206, 299} <= set(fr) and all(0 <= f < 300 for f in fr)


# ---- a caption on a figure, on any frame (salad_back u061: "$40M" rose through the caption on its entrance)

CAP_OCC = {"el": 2, "name": "span", "kind": "box", "role": "caption", "box": [690, 890, 1230, 985], "area": 0.02}


def _cap_geo(ink, hits=()):
    big = text(0, "$40M", [60, 427, 1748, 1078], px=598, ink=ink, opacity=0.45)
    cap = text(1, "valued at about forty", [705, 906, 1215, 975], role="caption", px=52)
    return {"texts": [big, cap], "occluders": [CANVAS, CAP_OCC], "hits": list(hits), "backs": []}


def test_figure_rising_through_the_caption_is_major_on_an_entrance_frame():
    # u061 +1 on the old entrance: em box to 1078, ink to 999; the caption pill from ~898
    f = frame_findings(beat("u061", "hero_number", 0, 142), _cap_geo([60, 495, 1748, 999]), 1, fps=30, settled=False)
    tc = [x for x in f if x.check == "text_caption"]
    assert len(tc) == 1 and tc[0].severity == "major" and tc[0].data["depth_px"] > 90
    assert tc[0].data["send_back_to"] == "shots" and "+1" in tc[0].detail


def test_caption_under_the_figure_feet_is_clean_by_its_ink():
    # the fixed entrance: the em box still reaches 1078 but the ink ends at 863, above the pill
    f = frame_findings(beat("u061", "hero_number", 0, 142), _cap_geo([60, 300, 1748, 863]), 1, fps=30, settled=False)
    assert [x for x in f if x.check == "text_caption"] == []


def test_bleed_dressing_behind_the_caption_is_not_a_caption_clash():
    # salad u006: the giant bleed words are tagged dressing; they sit under the caption by design
    geo = _cap_geo([60, 495, 1748, 999])
    geo["texts"][0]["role"] = "dressing"
    f = frame_findings(beat("u006", "doc_quote", 0, 142), geo, 1, fps=30, settled=False)
    assert [x for x in f if x.check == "text_caption"] == []


def test_caption_painted_over_a_figure_is_flagged_without_an_ink_box():
    geo = _cap_geo(None, hits=[{"text": 0, "by": 1, "glyphs": 1, "chars": "0", "first": 2, "idx": [2]}])
    geo["texts"][0].pop("ink")
    geo["texts"][0]["box"] = [60, 300, 1748, 880]   # box clear of the pill, but the caption is painted on a glyph
    f = frame_findings(beat("u061", "hero_number", 0, 142), geo, 1, fps=30, settled=False)
    assert [x.check for x in f if x.check == "text_caption"] == ["text_caption"]


def test_small_text_and_faded_figures_are_left_to_layout_qc():
    geo = _cap_geo([60, 495, 1748, 999])
    geo["texts"][0]["px"] = 50
    assert [x for x in frame_findings(beat(), geo, 1, fps=30) if x.check == "text_caption"] == []
    geo = _cap_geo([60, 495, 1748, 999])
    geo["texts"][0]["opacity"] = 0.2
    assert [x for x in frame_findings(beat(), geo, 1, fps=30) if x.check == "text_caption"] == []


def test_renderer_side_is_wired():
    js = (ROOT / "renderer" / "geometry_qc.mjs").read_text()
    assert "export function pageGeometry" in js and "elementsFromPoint" in js and "export function hookGeometry" in js
    assert "actualBoundingBoxDescent" in js and "ink: ink.map(r1)" in js   # the ink box (per glyph, round 9)
    for f in ("layout.mjs", "stills.mjs"):
        assert "--geometry" in (ROOT / "renderer" / f).read_text()
    # salad u009/u049: a highlight span that wraps was read as drawn over its own paragraph's text
    assert "if (p.kind === 'text' && e.contains(own)) continue;" in js


# ---- set dressing over text, and content off its ground's paper (the Desk's page)

def test_set_dressing_over_text_is_major_even_mid_build():
    clip = {"el": 4, "name": "path", "kind": "stroke", "sw": 4.8, "role": "dressing", "box": [250, -6, 310, 164],
            "area": 0.005}
    geo = {"texts": [text(0, "Opening the Tanks", [140, 100, 900, 180])], "occluders": [CANVAS, clip],
           "hits": [{"text": 0, "by": 1, "glyphs": 1, "chars": "n", "first": 4, "idx": [4]}], "backs": []}
    for settled in (True, False):
        f = run(geo, beat(comp="comparison"), settled=settled)
        assert checks(f) == {("text_dressing", "major")}, settled
        assert "set dressing" in f[0].detail and f[0].data["send_back_to"] == "shots"


def test_dressing_own_print_is_not_judged_as_copy():
    # a stamp's ring legend running off the frame is the prop's, not the component's
    geo = {"texts": [text(0, "LINE ITEM", [1700, 1040, 1850, 1110], role="dressing", offframe="ITEM", offframe_n=4)],
           "occluders": [CANVAS], "hits": [], "backs": []}
    assert run(geo) == []


def paper_geo(texts=(), spill=()):
    return {"texts": list(texts), "occluders": [CANVAS], "hits": [], "backs": [], "paper": [[79, 40, 1712, 1080]],
            "spill": list(spill)}


def test_content_off_paper_is_major():
    bar = {"name": "div", "kind": "box", "box": [140, 400, 1780, 480], "out": 68}
    f = run(paper_geo(spill=[bar]), beat(comp="comparison"))
    assert checks(f) == {("content_off_paper", "major")} and "1 painted element" in f[0].detail
    t = text(0, "$20M", [1650, 420, 1830, 500], ground=True)
    f = run(paper_geo(texts=[t]), beat(comp="comparison"), settled=False)  # any frame
    assert checks(f) == {("content_off_paper", "major")} and "$20M" in f[0].detail


def test_content_inside_paper_and_unlaid_text_are_clean():
    inside = text(0, "Haupt's capital", [140, 300, 600, 340], ground=True)
    caption = text(1, "the bank was short", [400, 950, 1700, 990], role="caption", ground=True)
    chrome = text(2, "Line Item", [1760, 1040, 1890, 1060])  # not laid on the paper (no ground flag)
    graze = {"name": "div", "kind": "box", "box": [140, 400, 1714, 480], "out": 2}  # within tolerance
    assert [x for x in run(paper_geo(texts=[inside, caption, chrome], spill=[graze])) if x.check == "content_off_paper"] == []
    # no paper published (every world but the Desk): nothing to judge
    g = paper_geo(spill=[{"name": "div", "kind": "box", "box": [0, 0, 1900, 100], "out": 300}])
    g["paper"] = []
    assert run(g) == []


# ---- maps: framing the marked places

def map_geo(places, span_km=500, lens=False):
    return {"texts": [], "occluders": [CANVAS], "hits": [], "backs": [],
            "maps": [{"span_km": span_km, "lens": lens, "places": [{"kind": k, "c": c} for k, c in places]}]}


def test_two_places_crowded_in_a_wide_map_are_major_unless_a_lens_parts_them():
    crowded = [("map", [947, 582]), ("map", [973, 569])]  # Bayonne and New York, 1% of the frame apart
    f = run(map_geo(crowded), beat(comp="route_map"))
    assert checks(f) == {("map_scale", "major")} and "1%" in f[0].detail
    assert run(map_geo(crowded + [("lens", [218, 842]), ("lens", [485, 662])], lens=True), beat(comp="route_map")) == []
    assert run(map_geo([("map", [1102, 266]), ("map", [818, 835])], span_km=3900), beat(comp="route_map")) == []


def test_a_one_place_locator_wider_than_a_region_is_major():
    f = run(map_geo([("map", [960, 575])], span_km=2966), beat(comp="route_map"))
    assert checks(f) == {("map_scale", "major")} and "2966 km" in f[0].detail
    assert run(map_geo([("map", [960, 575])], span_km=556), beat(comp="route_map")) == []
    # mid camera move: reported, minor
    f = run(map_geo([("map", [960, 575])], span_km=2966), beat(comp="route_map"), settled=False)
    assert checks(f) == {("map_scale", "minor")}


# ---- marquee rows (the name wall): cut at their band's edges and behind the print by design

def test_marquee_names_run_through_the_band_edge_and_behind_the_print():
    print_ = {"el": 3, "name": "img@portrait", "kind": "media", "role": "graphic", "box": [880, 400, 1040, 640],
              "area": 0.018}
    geo = {"texts": [text(0, "GOLDMAN SACHS", [-52, 366, 682, 448], marquee=True, offframe="G", offframe_n=1,
                          clipped="GO", clipped_n=2),
                     text(1, "JPMORGAN", [800, 478, 1200, 560], marquee=True)],
           "occluders": [CANVAS, print_], "hits": [{"text": 1, "by": 1, "glyphs": 5, "chars": "PMORG", "first": 1,
                                                    "idx": [1, 2, 3, 4, 5]}], "backs": []}
    assert run(geo, beat(comp="name_wall")) == []
    # the same text, not a marquee, is judged as before
    for t in geo["texts"]:
        t.pop("marquee")
    assert {"text_off_frame", "text_clipped", "text_crossed"} <= {x.check for x in run(geo, beat(comp="name_wall"))}


def test_paper_judges_drawn_glyphs_only():
    hidden = text(0, "BNP PARIBAS", [1767, 516, 2328, 597], ground=True, marquee=True, hidden=True)
    part = text(1, "MORGAN STANLEY", [1332, 478, 2115, 560], ground=True, marquee=True, vbox=[1332, 478, 1705, 560])
    assert run(paper_geo(texts=[hidden, part]), beat(comp="name_wall")) == []
