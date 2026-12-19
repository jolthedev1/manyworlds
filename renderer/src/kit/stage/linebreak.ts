// Line breaks for display type (type cards, hero phrases). Pure: no DOM, no React, so node tests run it as is.
//
// Was: SpotType cut a phrase into lines of EQUAL WORD COUNT and HeroNumber took the narrowest split, so the
// salad-oil film set "THE CASH A / POSITION DEMANDS", "HOW MUCH A / FIRM OWES", "PASSES RECEIPTS ON / TO BANKS",
// "ONE DAY OF / THE WEEK": a line that ends on an article or a preposition reads as a broken sentence. A split is
// now scored by its widest line, marked up for every line that ends on a word that leans on the next one.

/** Words that lean on the word after them: a display line never ends on one if a near-balanced split exists. */
export const LEANING = new Set([
  'a', 'an', 'the', 'of', 'in', 'on', 'to', 'at', 'by', 'for', 'from', 'with', 'into', 'onto', 'as', 'than', 'per',
  'and', 'or', 'but', 'nor', 'its', "it's", 'his', 'her', 'their', 'our', 'your', 'my', 'this', 'that', 'these',
  'those', 'no', 'every', 'each', 'one\'s', 'about', 'over', 'under', 'after', 'before', 'between', 'against',
]);
/** Verbs that read weakly at a line end ("THE OIL IS / IN BAYONNE"): a small mark-up, never a forced split. */
const SOFT = new Set(['is', 'was', 'are', 'were', 'be', 'been', 'has', 'had', 'have', 'will', 'would', 'can', 'could']);

export const LEAN_PENALTY = 0.7;
export const SOFT_PENALTY = 0.12;

const bare = (w: string) => w.toLowerCase().replace(/^[^a-z0-9$']+|[^a-z0-9%']+$/g, '');

/** How much a line ending on `w` is marked up. A comma or a full stop closes the phrase: no mark-up. */
export const tailPenalty = (w: string): number => {
  if (/[,.;:!?]$/.test(w)) return 0;
  const b = bare(w);
  return LEANING.has(b) ? LEAN_PENALTY : SOFT.has(b) ? SOFT_PENALTY : 0;
};

/** All ways to cut `n` words into `k` non-empty runs (k <= n), as the run lengths. Phrases are short (<= ~12). */
const compositions = (n: number, k: number): number[][] => {
  if (k === 1) return [[n]];
  const out: number[][] = [];
  for (let first = 1; first <= n - k + 1; first++) for (const rest of compositions(n - first, k - 1)) out.push([first, ...rest]);
  return out;
};

/** A line that closes on a comma or a colon ends a phrase: a small bonus ("ONE MEMBER FIRM, / IRA HAUPT"). */
export const CLAUSE_BONUS = 0.25;
/** A last line of one word under a line of three or more ("HELD BY IRA / HAUPT", "LENDING ON ALLIED'S /
 *  RECEIPTS") is an orphan: marked up so a phrase-true split that balances the lines wins. */
export const ORPHAN_PENALTY = 0.3;
/** Raggedness: the gap between the widest and narrowest line, as a share of the cost. */
export const RAGGED = 0.15;

/** Cost of a split: its widest line, marked up per leaning line end and for an orphaned last word, eased for a line
 *  that ends a clause, plus its raggedness (a two-line card reads as one shape when its lines are near equal). */
export const splitCost = (lines: string[], widthOf: (s: string) => number): number => {
  const widths = lines.map(widthOf);
  const widest = Math.max(...widths);
  let pen = 0;
  lines.forEach((l, i) => {
    if (i >= lines.length - 1) return;
    const tail = l.split(/\s+/).pop() ?? '';
    pen += tailPenalty(tail);
    if (/[,;:]$/.test(tail)) pen -= CLAUSE_BONUS;
    // "VALID / AND FORGED RECEIPTS": a lone word cut from the "and"/"or" that pairs it reads as a fragment
    if (!/\s/.test(l) && /^(and|or|nor)\b/i.test(lines[i + 1])) pen += LEAN_PENALTY;
  });
  const last = lines[lines.length - 1];
  if (lines.length > 1 && !/\s/.test(last)) {
    if (last.replace(/[^A-Za-z0-9]/g, '').length <= 3) pen += 0.2;
    if (lines[lines.length - 2].split(/\s+/).length >= 3) pen += ORPHAN_PENALTY;
  }
  return widest * (1 + Math.max(-0.2, pen)) + RAGGED * (widest - Math.min(...widths));
};

/** The best split of `text` into exactly `k` lines (fewer if it has fewer words). */
export const breakInto = (text: string, k: number, widthOf: (s: string) => number): string[] => {
  const w = text.split(/\s+/).filter(Boolean);
  const kk = Math.max(1, Math.min(k, w.length));
  let best: string[] = [w.join(' ')];
  let bestCost = Infinity;
  for (const runs of compositions(w.length, kk)) {
    let i = 0;
    const lines = runs.map((r) => {
      const l = w.slice(i, i + r).join(' ');
      i += r;
      return l;
    });
    const c = splitCost(lines, widthOf);
    if (c < bestCost - 1e-9) {
      bestCost = c;
      best = lines;
    }
  }
  return best;
};

/** Every line of a split that ends on a leaning word (what QC and the tests call a broken line). */
export const leaningEnds = (lines: string[]): string[] =>
  lines.slice(0, -1).filter((l) => tailPenalty(l.split(/\s+/).pop() ?? '') >= LEAN_PENALTY);
