"""Renderer card fixes from the current-code critic pass on salad_back (tests/fixtures/qc_truth_salad_back.json,
"current").

- ScaleChart: the title block owns the top-right corner; it was set bottom-right on the caption line, where the small
  item's label was printed on it ('quantity of oil' over 'Quantity of oil vs. warehouse receipts', u104, u113) or
  shared its baseline (u098, u154).
- Caption band: the spotlight quote box, the desk page's source tape and the certificate's sub and source end above
  the theme's caption-safe foot (the pill was painted over 'Nov. 20', u006, u019, u024, u112, u145).
- DocQuote / SpotWords: the giant bleed words are set dressing for the geometry probe; the quoted text loses its own
  outer quote marks (was '\u201c\u201cBoth').
- Hero subs: a sub that is a hedge or function words ('about', 'of them') is dropped; a real one sits under the
  bleed figure, never in the opposite corner (u023, u061, u068, u079).
- Chrome: only labels a component draws stand the chapter tag down (macro_insert's kicker is never drawn: 9 cards
  had no chapter mark).
- CaseFile: the drawer is on the cut frame (was blank paper, u018, u035, u070, u146).
- linebreak: no lone word on a type-card line ('AND THE OIL / IS / IN BAYONNE', u040) and 'New / York' (u057).
"""
import json
import shutil
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
KIT = ROOT / "renderer/src/kit"
ESBUILD = ROOT / "renderer/node_modules/.bin/esbuild"

needs_node = pytest.mark.skipif(not shutil.which("node") or not ESBUILD.exists(),
                                reason="needs node and the renderer's node_modules")


def _run(tmp_path, rel: str, expr: str):
    entry = tmp_path / "entry.ts"
    entry.write_text(f"import * as M from {json.dumps(str((KIT / rel).with_suffix('')))};\n"
                     f"console.log(JSON.stringify({expr}));\n")
    out = tmp_path / "e.cjs"
    subprocess.run([str(ESBUILD), str(entry), "--bundle", "--platform=node", "--format=cjs", "--log-level=error",
                    f"--outfile={out}"], check=True, cwd=ROOT / "renderer")
    return json.loads(subprocess.run(["node", str(out)], check=True, capture_output=True, text=True).stdout)


def _src(rel: str) -> str:
    return (KIT / rel).read_text()


CAPTION_TOP = 902  # 1080p top of a one-line caption pill: bottom 96 + 52px x 1.12 line + 24px padding


# ------------------------------------------------------------------ ScaleChart: title block off the small labels

@needs_node
def test_scale_chart_title_clear_of_small_item_labels(tmp_path):
    top = _run(tmp_path, "stage/NumberMoves.tsx", "M.SCALE_TITLE_TOP")
    s = _src("stage/NumberMoves.tsx")
    assert "bottom: (bottom + 10) * u, textAlign: 'right'" not in s, "the title block is back on the caption line"
    assert "top: SCALE_TITLE_TOP * u" in s
    # the small items' figure tops (y1 - 120k - 110, y1 = 120 + side, side <= 750 with captions) for k = 1, 2;
    # the title block (kicker 32 + title 44 x2 lines + ratio 32, ~200px) ends above the highest of them
    side = min(1080 - 130 - 200, 760)
    small_tops = [120 + side - 120 * k - 110 for k in (1, 2)]
    assert top + 200 < min(small_tops)
    # and right of the big square (x0 220 + side): its width is capped there
    assert "maxWidth: (1920 - 110 - (x0 + side + 90)) * u" in s


# ------------------------------------------------------------------ hero subs

@needs_node
def test_hero_sub_drops_hedges_and_function_words(tmp_path):
    subs = ["about", "of them", "Of them.", "roughly", "", "of capital is short", "Haupt\u2019s capital deficiency",
            "of financing for one", "financial institutions left", "receipts"]
    r = _run(tmp_path, "stage/HeroNumber.tsx", f"{json.dumps(subs)}.map((x) => M.heroSubStands(x))")
    assert r == [False, False, False, False, False, True, True, True, True, True]


def test_hero_subs_drawn_only_when_they_stand_and_under_the_bleed_figure():
    h = _src("stage/HeroNumber.tsx")
    assert "const sub = heroSubStands(props.sub) && !subEcho ? str(props.sub) : '';" in h
    assert "{props.sub}" not in h
    c = _src("worlds/compositions.tsx")
    bleed = c[c.index("export const SpotBleed"):c.index("export const SpotSplit")]
    assert "heroSubStands(props.sub)" in bleed
    assert "{str(props.sub)}" not in bleed, "the sub is back in the corner block"
    assert "top: (base + 0.05 * size + 10) * u" in bleed  # under the figure, below the '$' descender
    eng = c[c.index("export const EngravedNumber"):c.index("export const SPOT_BLEED_MAX")]
    assert "heroSubStands(props.sub)" in eng


@needs_node
def test_spot_bleed_sub_room_keeps_figure_and_sub_off_the_caption(tmp_path):
    r = _run(tmp_path, "worlds/compositions.tsx", "[M.SPOT_BLEED_BASELINE, M.SPOT_SUB_ROOM, M.SPOT_BLEED_MAX]")
    base0, room, mx = r
    base = base0 - room
    size = min(mx, (base - 150) / 0.85)
    sub_bottom = base + 0.05 * size + 10 + 46 * 1.15
    assert sub_bottom < CAPTION_TOP - 20
    assert base - 0.85 * size >= 140  # the '$' keeps headroom under the chapter tag


# ------------------------------------------------------------------ caption band

@needs_node
def test_certificate_sub_and_source_end_above_the_caption_band(tmp_path):
    r = _run(tmp_path, "worlds/compositions.tsx",
             "[[440, true, 840], [440, false, 840], [200, true, 840], [440, true, 970]].map(([s, b, f]) => "
             "M.engravedLayout(s as number, b as boolean, f as number))")
    for (size, sub, foot), lay in zip([[440, True, 840], [440, False, 840], [200, True, 840], [440, True, 970]], r):
        src_bottom = lay["srcY"]
        assert src_bottom <= foot
        if sub:
            assert lay["cy"] + size * 0.5 + 50 + 58 < lay["srcY"] - 18
        assert lay["cy"] - size * 0.36 > 150  # the figure's top stays inside the note's frame
    assert r[3]["cy"] == 560  # no captions: the certificate keeps its layout


def test_compositions_keep_text_above_the_theme_foot():
    c = _src("worlds/compositions.tsx")
    words = c[c.index("export const SpotWords"):c.index("// ---", c.index("export const SpotWords"))]
    assert "bottom: (1080 - bottom + 10) * u" in words and "bottom: 90 * u" not in words
    desk = c[c.index("export const DeskPage"):c.index("export const DeskPrint")]
    assert "const tapeY = Math.min(950, bottom - 60);" in desk
    assert "y={950}" not in desk and "y={960}" not in desk
    eng = c[c.index("export const EngravedNumber"):c.index("export const SPOT_BLEED_MAX")]
    assert "bottom: 128 * u" not in eng and "engravedLayout(size, !!sub, bottom)" in eng


# ------------------------------------------------------------------ DocQuote: dressing and quote marks

@needs_node
def test_doc_quote_strips_its_own_outer_quote_marks(tmp_path):
    xs = ["\u201cBoth Ira Haupt and Williston & Beane were suspended on Nov. 20\u201d", "\u201c\u201cafter these\u201d",
          "\"plain\"", "a closing mark only\u201d", "no marks", "\u2026also that these receipts"]
    r = _run(tmp_path, "stage/DocQuote.tsx", f"{json.dumps(xs)}.map((x) => M.stripOuterQuotes(x))")
    assert r == ["Both Ira Haupt and Williston & Beane were suspended on Nov. 20", "after these", "plain",
                 "a closing mark only", "no marks", "\u2026also that these receipts"]


def test_bleed_words_are_dressing_and_every_doc_quote_strips_marks():
    c = _src("worlds/compositions.tsx")
    words = c[c.index("export const SpotWords"):c.index("// ---", c.index("export const SpotWords"))]
    assert 'data-qc="dressing"' in words
    assert "const quote = stripOuterQuotes(props.text);" in words and "&ldquo;{quote}&rdquo;" in words
    assert "stripOuterQuotes(props.text)" in c[c.index("export const DeskPage"):c.index("export const DeskPrint")]
    assert "const text = stripOuterQuotes(props.text);" in _src("stage/DocQuote.tsx")


# ------------------------------------------------------------------ Chrome: drawn labels only

@needs_node
def test_chapter_tag_stands_down_only_for_drawn_labels(tmp_path):
    cases = [({"kicker": "Fridays in Bayonne"}, "macro_insert"), ({"kicker": "Fridays in Bayonne"}, "hero_number"),
             ({"pill": "Fridays in Bayonne"}, "hero_number"), ({"kicker": "Fridays in Bayonne"}, "route_map"),
             ({"kicker": "FRIDAYS IN BAYONNE"}, ""), ({"kicker": "Other"}, "route_map")]
    r = _run(tmp_path, "stage/Chrome.tsx",
             f"{json.dumps(cases)}.map(([p, c]) => M.cardNamesChapter(p as any, 'Fridays in Bayonne', c as string))")
    assert r == [False, False, True, True, True, False]
    assert "cardNamesChapter(props0, ch.label, beat?.graphic?.component ?? '')" in _src("stage/Chrome.tsx")


# ------------------------------------------------------------------ CaseFile: no blank cut

@needs_node
def test_case_file_is_on_the_cut_frame(tmp_path):
    floor = _run(tmp_path, "stage/CaseFile.tsx", "M.CASE_CUT_FLOOR")
    assert floor >= 0.8  # round 2: 0.6 read washed out on the cut (u070)
    s = _src("stage/CaseFile.tsx")
    assert "<AbsoluteFill style={{opacity: fade}}>" not in s  # the drawer itself never fades
    assert "[i * 2, i * 2 + 8], [CASE_CUT_FLOOR, 1], {extrapolateLeft: 'clamp'" in s
    assert "[2, 10], [CASE_CUT_FLOOR, 1]" in s
    assert "[0, 10], [0, 1]" not in s


# ------------------------------------------------------------------ linebreak

CARDS = ["AND THE OIL IS IN BAYONNE", "LINE GETS LEFT WITH THE HOLE", "THE FIRST JOB IS TO PAY",
         "HAS THE SHAPE OF AN ENDING", "COUNT HAD ANOTHER NAME ON IT", "GIVES THE GAP IN TWO LINES",
         "THE DAY THE MEMBER CAN'T PAY", "AS GOOD AS CASH", "AMERICAN EXPRESS"]
WIDTH = ("(s: string) => [...s].reduce((a, c) => a + (c === ' ' ? 0.3 : 'IJ,.\\''.includes(c) ? 0.35 : "
         "'MW'.includes(c) ? 1.0 : 0.72), 0)")


@needs_node
def test_type_cards_leave_no_word_alone(tmp_path):
    r = _run(tmp_path, "stage/linebreak.ts",
             f"{json.dumps(CARDS)}.map((t) => {{ const n = t.split(' ').length; "
             f"return M.breakPhrase(t, n <= 2 ? 1 : n <= 5 ? 2 : 3, {WIDTH}); }})")
    for text, lines in zip(CARDS, r):
        assert " ".join(lines) == text
        if len(lines) > 1:
            assert all(" " in l or len(lines) < 3 and len(l) > 3 for l in lines), (text, lines)
    assert r[0] == ["AND THE OIL", "IS IN BAYONNE"]
    assert r[1] == ["LINE GETS LEFT", "WITH THE HOLE"]
    assert "breakPhrase(text" in _src("worlds/compositions.tsx")


@needs_node
def test_bind_phrase_keeps_names_and_short_tails_together(tmp_path):
    xs = ["Forged receipts were taken from Bayonne to New York", "paid to Ira Haupt and the banks", "one word",
          "Down to the single contract."]
    r = _run(tmp_path, "stage/linebreak.ts", f"{json.dumps(xs)}.map((x) => M.bindPhrase(x))")
    assert "New\u00a0York" in r[0] and "to\u00a0New" not in r[0]
    assert "Ira\u00a0Haupt" in r[1] and "to\u00a0Ira" not in r[1]
    assert r[2] == "one\u00a0word" or r[2] == "one word"
    assert r[3].replace("\u00a0", " ") == xs[3]
    assert "{bindPhrase(line)}" in _src("MacroInsert.tsx")


def test_doc_quote_draws_its_closing_mark_in_the_last_lines_text_run():
    # the text's own marks are stripped, so the card closes the quote itself: in the same text run as the line's tail,
    # so a quote ending on an elision ('was 3.69 cents...') is not read as a label cut with an ellipsis (text_truncated)
    s = _src("stage/DocQuote.tsx")
    assert "const pre = has ? text.slice(ln.start, a) : ln.text + close;" in s
    assert "const post = punctOnly ? '' : tail + (has ? close : '');" in s  # never a lone run of punctuation



# ------------------------------------------------------------------ round 2

def _lum(h):
    c = [int(h[1 + 2 * i:3 + 2 * i], 16) / 255 for i in range(3)]
    c = [v / 12.92 if v <= 0.03928 else ((v + 0.055) / 1.055) ** 2.4 for v in c]
    return 0.2126 * c[0] + 0.7152 * c[1] + 0.0722 * c[2]


def _contrast(a, b):
    x, y = sorted([_lum(a), _lum(b)], reverse=True)
    return (x + 0.05) / (y + 0.05)


@needs_node
def test_case_file_text_reaches_body_and_label_contrast(tmp_path):
    pairs = [["#8A8780", "#F6F2EA"], ["#C0662A", "#FFFFFF"], ["#6E6A62", "#EEE8DC"], ["#F6F2EA", "#17191E"]]
    r = _run(tmp_path, "stage/CaseFile.tsx",
             f"[{json.dumps(pairs)}.map(([f, b]) => M.darkenTo(f, b, M.CASE_BODY_CONTRAST)), "
             f"{json.dumps(pairs)}.map(([f, b]) => M.darkenTo(f, b, M.CASE_LABEL_CONTRAST)), M.CASE_BODY_CONTRAST]")
    body, label, k = r
    assert k >= 7
    for (f, b), c7, c45 in zip(pairs, body, label):
        assert _contrast(c7, b) >= 7 and _contrast(c45, b) >= 4.5, (f, b, c7, c45)
    s = _src("stage/CaseFile.tsx")
    assert "color={kickerInk}" in s and "color={sourceInk}" in s and "alpha(ink, 0.65)" not in s


@needs_node
def test_a_sub_the_caption_is_saying_is_dropped(tmp_path):
    cases = [["of capital is short", "with about eight million dollars of capital is short on a bet"],
             ["Haupt\u2019s capital deficiency", "The point was its own member firm: about twenty million dollars short"],
             ["of financing for one", "than four dollars of financing for one oil company"],
             ["receipts", "the receipts"]]
    r = _run(tmp_path, "../beats/captionTrack.tsx",
             f"{json.dumps(cases)}.map(([t, w]) => M.echoesWords(t, w.split(' ')))")
    assert r == [True, False, True, False]  # one word never counts as an echo
    assert "<CaptionTrackProvider captions={showCaptions ? plan.captions ?? [] : []}>" in (
        ROOT / "renderer/src/Video.tsx").read_text()
    h = _src("stage/HeroNumber.tsx")
    assert "heroSubStands(props.sub) && !subEcho" in h and "!labelEcho" in h
    c = _src("worlds/compositions.tsx")
    assert c.count("heroSubStands(props.sub) && !subEcho") == 2  # SpotBleed and the certificate


@needs_node
def test_bleed_words_are_whole_inside_the_frame_and_quiet(tmp_path):
    phrases = ["Both Ira Haupt and Williston & Beane were suspended", "the indictment by a Federal grand jury",
               "after these brokerage houses", "Soybean oil in"]
    r = _run(tmp_path, "worlds/compositions.tsx",
             f"[{json.dumps(phrases)}.map((p) => M.spotWordsLayout(p, {WIDTH.replace('(s: string) =>', '(s: string) => 100 *')})), M.SPOT_WORDS]")
    lays, sw = r
    for lay in lays:
        assert 1 <= len(lay["words"]) <= 3
        size, top = lay["size"], lay["top"]
        for w in lay["words"]:
            width = size * sum(0.3 if c == " " else 0.35 if c in "IJ,.'" else 1.0 if c in "MW" else 0.72 for c in w)
            assert sw["margin"] + width + sw["drift"] <= 1920, (w, size)
        assert top >= sw["top"] and top + size * (len(lay["words"]) * sw["lead"] + 1 - sw["lead"]) <= 1080
    assert lays[0]["words"] == ["IRA", "HAUPT"]   # one phrase that reads alone (spotWordsPick)
    assert sw["tone"] <= 0.3  # one tone off the ground: texture, not a headline
    c = _src("worlds/compositions.tsx")
    words = c[c.index("export const SpotWords"):c.index("// ---", c.index("export const SpotWords"))]
    assert "(-30 + i * 260)" not in words and "* 300" not in words  # no crop, no entrance from off frame


@needs_node
def test_no_type_card_line_ends_on_a_copula_or_function_word(tmp_path):
    cards = CARDS + ["THE FIRST JOB IS TO PAY", "THE OIL WAS IN BAYONNE AFTER ALL"]
    r = _run(tmp_path, "stage/linebreak.ts",
             f"{json.dumps(cards)}.map((t) => {{ const n = t.split(' ').length; "
             f"return M.breakPhrase(t, n <= 2 ? 1 : n <= 5 ? 2 : 3, {WIDTH}); }})")
    bad = {"is", "was", "are", "were", "the", "of", "to", "a", "an", "and"}
    for text, lines in zip(cards, r):
        assert all(l.split()[-1].lower() not in bad for l in lines[:-1]), (text, lines)
    assert r[-2] != ["THE FIRST", "JOB IS", "TO PAY"]


@needs_node
def test_certificate_shows_its_figure_outline_on_the_cut(tmp_path):
    floor = _run(tmp_path, "worlds/compositions.tsx", "M.ENGRAVED_CUT_FLOOR")
    assert 0.2 <= floor <= 0.6
    c = _src("worlds/compositions.tsx")
    eng = c[c.index("export const EngravedNumber"):c.index("export const SPOT_BLEED_MAX")]
    i = eng.index("strokeOpacity={ENGRAVED_CUT_FLOOR}")
    assert i < eng.index("clipPath={`url(#${id}c)`}")  # outside the engraving's wipe



@needs_node
def test_bleed_words_stand_above_the_quote_box(tmp_path):
    quote = "the New York Stock Exchange and Haupt's creditor banks entered into an agreement whereby the Exchange " \
            "would advance a fund to pay Haupt's approximately 20 thousand customers and the banks would defer their claims"
    r = _run(tmp_path, "worlds/compositions.tsx",
             f"(() => {{ const top = M.spotQuoteTop({json.dumps(quote)}, true, 840); "
             f"return [top, M.spotWordsLayout('the New York', (s: string) => 72 * s.length, top - M.SPOT_WORDS.gap), M.SPOT_WORDS]; }})()")
    top, lay, sw = r
    bottom = lay["top"] + lay["size"] * (len(lay["words"]) * sw["lead"] + 1 - sw["lead"])
    assert bottom <= top - sw["gap"] + 0.5 and lay["size"] >= sw["minSize"]
    assert sw["top"] >= 90  # clear of the chapter tag (y 34..60)


@needs_node
def test_source_tape_keeps_the_outlet_whole_and_strands_no_word(tmp_path):
    xs = ["FOOD-OIL CHECKING DESCRIBED AS WEAK - THE NEW YORK TIMES", "The Vanishing Salad Oil: A $100 Million Mystery",
          "The New Yorker \u00b7 1964-11-14"]
    r = _run(tmp_path, "worlds/compositions.tsx", f"{json.dumps(xs)}.map((x) => M.tapeText(x))")
    assert r[0].endswith("WEAK\u00a0- THE\u00a0NEW\u00a0YORK\u00a0TIMES")
    assert r[1].endswith("Million\u00a0Mystery")
    assert r[2].endswith("\u00b7 1964-11-14")
    for a, b in zip(xs, r):
        assert b.replace("\u00a0", " ") == a
    c = _src("worlds/compositions.tsx")
    tape = c[c.index("const Tape: React.FC"):c.index("const Paper: React.FC")]
    assert "const line = tapeText(text);" in tape and "Math.min(need, 1920 - x - 60)" in tape


def test_spot_words_quote_box_is_readable_on_the_cut():
    """u006 cut+2 showed only the bleed words and the caption: the quote box faded in on the highlight sync."""
    c = _src("worlds/compositions.tsx")
    sw = c[c.index("export const SpotWords"):c.index("// ---", c.index("export const SpotWords"))]
    assert "opacity: SPOT_QUOTE_CUT_FLOOR + (1 - SPOT_QUOTE_CUT_FLOOR) * ramp(frame, 0, 8)" in sw
    assert "ramp(frame, hl" not in sw
    floor = float(c.split("export const SPOT_QUOTE_CUT_FLOOR = ")[1].split(";")[0])
    assert floor >= 0.8


@needs_node
def test_a_ledger_amount_without_a_label_is_centred(tmp_path):
    """u011: '8,043' alone at the right of an empty ledger line read as a missing description."""
    expr = ("[['Eight thousand', ''].map((l) => M.ledgerLayout(l, (maxW, max) => Math.min(max, maxW / 3), (s) => s * 3)),"
            " M.LEDGER_CENTRE]")
    (with_label, bare), centre = _run(tmp_path, "MacroInsert.tsx", expr)
    assert with_label["right"] == 1830 and with_label["size"] <= 250          # labelled: the money columns, as before
    assert abs((bare["left"] + bare["right"]) / 2 - centre) < 1e-6           # unlabelled: centred on the frame
    assert bare["size"] >= with_label["size"]
    # the frame spans sheet x 140..2060 (the sheet sits at x -140): the bare amount stays well inside it
    assert bare["left"] > 300 and bare["right"] < 1900


@needs_node
def test_a_three_line_type_card_keeps_40px_above_the_caption_pill(tmp_path):
    """caption crowding: a three-line spot_type card centred in the whole frame ended ~25px over the pill."""
    expr = ("[[220, 3, true, 840], [220, 3, false, 840], [300, 2, true, 840], [420, 1, true, 840], [220, 3, true, 970]]"
            ".map(([f, n, p, foot]) => [M.spotTypeLayout(f, n, p, foot), foot, M.SPOT_TYPE])")
    for lay, foot, T in _run(tmp_path, "worlds/compositions.tsx", expr):
        pill_top = foot + T["pillTop"]
        fy = 1080 * T["focus"]
        end_on_screen = fy + (lay["end"] - fy) * T["push"]       # after the beat's push-in
        assert pill_top - end_on_screen >= T["gap"] - 0.5, (lay, foot)
        assert lay["top"] >= T["top"] and lay["size"] > 100
    c = _src("worlds/compositions.tsx")
    st = c[c.index("export const SpotType: React.FC"):c.index("// ---", c.index("export const SpotType: React.FC"))]
    assert "spotTypeLayout(" in st and "paddingTop: top * u" in st
    assert "translateY(${-(1 - r) * 18 * u}px)" in st     # the entrance drops in from above, never toward the pill
    assert T["gap"] >= 40


@needs_node
def test_stamp_ring_and_scale_square_end_clear_of_the_caption_pill(tmp_path):
    """Viewer pass: the stamp's lower rim met the caption pill (u057, u131); the scale chart's big square ended at
    y 870, its edge on the pill (u098). Both now end >= 40px above the pill (top ~902) after a 4.5% push-in."""
    S = _run(tmp_path, "MacroInsert.tsx", "M.STAMP_LAYOUT")
    push = lambda y, k=1.045, f=0.46 * 1080: f + (y - f) * k
    for size, y in ((S["size"], S["y"]), (S["sizeValue"], S["yValue"])):
        rim = S["sheetY"] + y + size
        assert push(push(rim), 1.025, 0.52 * 1080) <= 902 - 40, (size, y)
        assert S["sheetY"] + y >= 60                                  # and the ring's top stays in frame
    foot = _run(tmp_path, "stage/NumberMoves.tsx", "M.SCALE_CAPTION_FOOT")
    side = min(1080 - 130 - foot, 760)
    assert push(120 + side) <= 902 - 40


@needs_node
def test_source_lines_and_the_tape_are_phone_readable(tmp_path):
    """Viewer pass: the certificate's and the bleed quote's source were 16px caps, the tape 17px."""
    T = _run(tmp_path, "worlds/compositions.tsx", "M.SMALL_TYPE")
    assert T["source"] >= 24 and T["tape"] >= 22
    assert _run(tmp_path, "stage/DocQuote.tsx", "M.DOCQUOTE_SOURCE_PX") >= 24          # the archive quote's source (was 21)
    assert "<Label size={DOCQUOTE_SOURCE_PX}" in _src("stage/DocQuote.tsx")
    c = _src("worlds/compositions.tsx")
    for comp in ("export const EngravedNumber", "export const SpotWords", "const Tape: React.FC"):
        body = c[c.index(comp):c.index("\n};\n", c.index(comp))]
        assert "fontSize: 16 * u" not in body and "fontSize: 17 * u" not in body, comp
        assert "SMALL_TYPE." in body, comp


@needs_node
def test_a_print_with_no_title_is_not_captioned_with_a_bare_comma(tmp_path):
    """u014/u028/u123/u150: the print's border read ', 1957'."""
    r = _run(tmp_path, "worlds/compositions.tsx",
             "[['', '1957'], ['An office', '1960'], ['An office', ''], [undefined, undefined], ['  ', '1956']]"
             ".map(([t, p]) => M.printCaption(t, p))")
    assert r == ["1957", "An office, 1960", "An office", "", "1956"]
    c = _src("worlds/compositions.tsx")
    dp = c[c.index("export const DeskPrint"):c.index("\n};\n", c.index("export const DeskPrint"))]
    assert "{printCaption(props.title, props.pill)}" in dp and "`, ${" not in dp
    assert "y={Math.min(940, bottom - 60)}" in dp          # the print's tape stays above the caption band


@needs_node
def test_bleed_words_are_one_phrase_that_reads_alone(tmp_path):
    """The bleed is ONE noun phrase from the highlight that reads alone: a figure (whole: u109 set '$20,000,000' as
    '$20 / 000 / 000'), a name, or a noun with its modifier or determiner. None: no bleed. Was: the content words
    wherever they stood ('IT HAD BORROWED' u023; 'FULL DISCRETION USE', 'FUTURE UAL MPH' in ep01/ep02)."""
    xs = ["the neighborhood of $20,000,000.", "it had borrowed against the oil", "Both Ira Haupt and Williston",
          "It was in the tanks", "it is", "\u201cafter these brokerage houses\u201d", "full discretion to use",
          "future UAL MPH", "United has full discretion to use the future UAL MPH proceeds",
          "Both firms were suspended by the exchange on Nov. 20", "and that is how the money moved",
          "the oil was in Bayonne"]
    r = _run(tmp_path, "worlds/compositions.tsx", f"{json.dumps(xs)}.map((x) => M.spotWordsPick(x))")
    assert r[0] == ["$20,000,000"]
    assert r[1] == ["OIL"]
    assert r[2] == ["IRA", "HAUPT"]
    assert r[3] == ["TANKS"]
    assert r[4] == []                                # nothing reads alone: no bleed
    assert r[5] == ["BROKERAGE", "HOUSES"]
    assert r[6] == ["FULL", "DISCRETION"]
    assert r[7] == []                                # acronyms and a lone modifier
    assert r[8] == ["FULL", "DISCRETION"]
    assert r[9] == ["NOV", "20"]                     # a day keeps its month; a bare '20' does not read alone
    assert r[10] == ["MONEY"]                        # not 'MONEY MOVED'
    assert r[11] == ["BAYONNE"]
    lay = _run(tmp_path, "worlds/compositions.tsx", "M.spotWordsLayout('future UAL MPH', (s: string) => 72 * s.length)")
    assert lay["words"] == [] and lay["size"] == 0
    c = _src("worlds/compositions.tsx")
    assert "const all = spotWordsPick(phrase);" in c


@needs_node
def test_calendar_grid_reads_on_the_cut_and_the_note_clears_the_pill(tmp_path):
    """u005: the cut frame was an almost empty page; the note sat ~24px over the caption pill."""
    C = _run(tmp_path, "stage/CalendarPage.tsx", "M.CAL")
    assert C["cutFloor"] >= 0.8
    c = _src("stage/CalendarPage.tsx")
    assert "interpolate(frame, [0, 12], [0, 1]" not in c
    assert c.count("[CAL.cutFloor, 1]") >= 5          # the page, the title and every grid (month, week, year)
    assert "opacity: noteIn" in c and "ringP" in c     # only the ring and the note animate in
    # the note's box (48px SubLine, ~62px tall) ends >= 40px above the pill (top ~902) after a 4.5% push-in
    end = 1080 - C["noteFoot"]
    assert 496.8 + (end - 496.8) * 1.045 <= 902 - 40
    assert C["noteBand"] >= C["noteFoot"] - 200 + 62 - 10   # the grid stays above the note


@needs_node
def test_map_credit_is_pinned_to_the_frame_inside_the_safe_area(tmp_path):
    """u015: the map-data credit rode the push toward the frame edge and the sheet's border."""
    M = _run(tmp_path, "GeoRouteMap.tsx", "M.MAP_CREDIT")
    assert M["left"] >= 96 and M["bottom"] >= 54 and M["size"] >= 22
    assert 1080 - M["bottom"] - M["size"] * 1.2 > 960        # under the caption pill, never on it
    g = _src("GeoRouteMap.tsx")
    assert "<FramePinned>" in g and "<SourceNote" not in g
    cam = (KIT.parent / "beats/Camera.tsx").read_text()
    assert "export const FramePinned" in cam and "scale(${1 / cam.scale}) translateX(${-cam.tx}px)" in cam
    assert "<CameraNow.Provider value={{scale, tx, origin: originOf(camera)}}>" in cam


@needs_node
def test_chapter_tag_source_slug_and_case_tabs_are_at_least_22px(tmp_path):
    assert _run(tmp_path, "stage/Stage.tsx", "M.CHAPTER_TAG_PX") >= 22
    assert _run(tmp_path, "stage/parts.tsx", "M.SOURCE_SLUG")["size"] >= 22
    assert "fontSize: CHAPTER_TAG_PX * u" in _src("stage/Stage.tsx")
    w = "(t, s) => t.length * s * 0.72 + 0.1 * s * t.length"
    names = ["New York Times", "Food-Oil Checking Described as Weak", "The New Yorker", "In Re Ira Haupt & Company",
             "The Vanishing Salad Oil: A $100 Million Mystery", "Seligson case"]
    expr = (f"(() => {{ const N = {json.dumps(names)}; const w = {w};"
            " const tabW = (k) => (1560 - 14 * (k - 1)) / k;"
            " const fit = (i, wd) => M.fitTabName({tab: N[i], year: ''}, wd - 32, 70, w);"
            " const win = M.caseTabWindow(N.length, 5, tabW, (i, wd) => fit(i, wd).fits);"
            " return [win, N.slice(win.from, win.from + win.k).map((_, j) => fit(win.from + j, tabW(win.k)))]; })()")
    win, fits = _run(tmp_path, "stage/CaseFile.tsx", expr)
    assert win["from"] <= 5 < win["from"] + win["k"]           # the active file is always shown
    assert all(f["fits"] and f["size"] >= 22 for f in fits), fits
    assert win["k"] >= 2
    c = _src("stage/CaseFile.tsx")
    assert "file ${activeAll + 1} of ${total}" in c              # the count is of all the files, not the shown tabs


@needs_node
def test_a_roll_and_a_ledger_show_the_true_figure_outline_on_the_cut(tmp_path):
    """u135: the roll's cut frame was a blur; u011/u041: the ledger's cut read '8,04'."""
    h = _src("stage/HeroNumber.tsx")
    assert "WebkitTextStroke" in h and "HERO_ROLL_OUTLINE" in h and "{finalText}</span>" in h
    r = _run(tmp_path, "MacroInsert.tsx", "[0, 0.5, 1].map((g) => M.ledgerGlyphStyle(g, '#A8321A', 1)).concat([M.LEDGER_OUTLINE])")
    *styles, floor = r
    assert 0.2 <= floor <= 0.6
    assert styles[0]["color"] == "transparent" and styles[0]["WebkitTextStroke"]   # not inked yet: its outline
    assert "WebkitTextStroke" not in styles[2] or styles[2]["WebkitTextStroke"] is None
    assert "ledgerGlyphStyle(glyphInk(ink, i, text.length), red, u)" in _src("MacroInsert.tsx")


@needs_node
def test_layouts_spaced_around_the_tag_clear_the_22px_tag(tmp_path):
    """At 22px the tag spans y 34..~70 and, for '04 EIGHT THOUSAND AND FORTY-THREE', x 40..~634: the certificate's
    corner medallion (u024) and the desk's top clip (u070) sat under it."""
    top = _run(tmp_path, "worlds/compositions.tsx", "M.ENGRAVED_TOP")
    assert top - 30 >= 70 + 10                       # the medallion (r 30) is clear of the tag's foot
    g = (KIT / "worlds/grounds.tsx").read_text()
    assert "hash01(s + 3) * 260, 664)" in g          # the top clip starts right of the widest tag
    sw = _run(tmp_path, "worlds/compositions.tsx", "[M.SPOT_WORDS.top, M.SPOT_TYPE.top]")
    assert min(sw) >= 70 + 20


@needs_node
def test_a_qualifier_pill_stands_over_its_figure_and_other_pills_stay_chips(tmp_path):
    """u024: 'More than' was a small chip (or 22px caps in the opposite top corner) far from '$4'."""
    xs = ["More than", "about", "Up to", "nearly", "Who Pays", "Eight Thousand and Forty-Three", "1963", "", None]
    r = _run(tmp_path, "stage/HeroNumber.tsx", f"[{json.dumps(xs)}.map((x) => M.pillQualifies(x)), [100, 300, 700].map(M.qualifierSize)]")
    assert r[0] == [True, True, True, True, False, False, False, False, False]
    assert r[1][0] >= 40 and r[1][1] == 60 and r[1][2] <= 84             # scaled with the figure, never under 40px
    h = _src("stage/HeroNumber.tsx")
    assert "props.pill && qualifies ?" in h and "width: figW * u, textAlign: 'left'" in h
    assert "<Pill text={props.pill} tone=\"ink\" size={34}" in h            # any other pill: the chip, as before
    c = _src("worlds/compositions.tsx")
    eng = c[c.index("export const EngravedNumber"):c.index("\n};\n", c.index("export const EngravedNumber"))]
    assert "pillQualifies(props.pill) ?" in eng and "top: 168 * u" in eng   # the non-qualifier rule-flanked label stays
    bl = c[c.index("export const SpotBleed"):c.index("\n};\n", c.index("export const SpotBleed"))]
    assert "props.pill && !qual" in bl and "qual ? (floor - 8 - 84 * 1.15 - 110) / 0.86" in bl


@needs_node
def test_map_credit_is_short_and_names_airports_only_when_drawn(tmp_path):
    r = _run(tmp_path, "GeoRouteMap.tsx", "[M.mapCredit(false), M.mapCredit(true), M.MAP_CREDIT]")
    assert r[0] == "Map: Natural Earth" and "OurAirports" in r[1] and "OurAirports" not in r[0]
    M = r[2]
    assert M["left"] + len(r[1]) * M["size"] * 0.8 <= M["maxRight"] <= 1920 - 96 - 300   # one line, left of the bug
    g = _src("GeoRouteMap.tsx")
    assert "usedAirports = true" in g and "fitSize(credit.toUpperCase()" in g and "whiteSpace: 'nowrap'" in g


@needs_node
def test_roll_outline_is_over_the_wheels_and_reads(tmp_path):
    """u135 at phone size: the 0.35 outline under 0.8 blurred wheels was lost."""
    o, w = _run(tmp_path, "stage/HeroNumber.tsx", "[M.HERO_ROLL_OUTLINE, M.HERO_ROLL_WHEEL]")
    assert o >= 0.7 and w <= 0.4
    h = _src("stage/HeroNumber.tsx")
    assert h.index("opacity: HERO_ROLL_WHEEL") < h.index("{finalText}</span>")      # the outline is drawn after (over)


@needs_node
def test_ghost_word_is_whole_inside_the_frame(tmp_path):
    """ep01 s08: 'GOLDMAN SACHS' was set ~2040px wide and cut by both edges."""
    w = "(t, max) => Math.min(max, 1660 / (t.length * 0.9) * 1)"
    r = _run(tmp_path, "stage/Stage.tsx", f"[['GOLDMAN SACHS', 'UNITED', 'A'].map((t) => M.ghostSize(t, {w})), M.GHOST]")
    sizes, G = r
    assert G["room"] <= 1920 - 2 * 96 - 2 * 40 and all(s <= G["max"] for s in sizes)
    assert sizes[0] * 13 * 0.9 <= G["room"]
    assert 'data-qc="dressing"' in _src("stage/Stage.tsx")


@needs_node
def test_desk_print_focus_uses_the_schemas_0_to_100_scale(tmp_path):
    """A print with focus 50/45 rendered blank: the desk print read focus as 0-1 (x100 = 5000%)."""
    r = _run(tmp_path, "worlds/compositions.tsx", "[[50, 50], [45, 45], [0, 50], [100, 50], [150, 50], [-5, 50], [undefined, 50], [null, 45], ['', 45]].map(([v, f]) => M.printFocus(v, f))")
    assert r == [50, 45, 0, 100, 100, 0, 50, 45, 45]
    c = _src("worlds/compositions.tsx")
    assert "printFocus(props.focus_x, 50)}% ${printFocus(props.focus_y, 45)}%" in c and "num(props.focus_x, 0.5) * 100" not in c
