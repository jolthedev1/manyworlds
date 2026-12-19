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

export const LEAN_PENALTY = 0.45;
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

/** Cost of a split: its widest line, marked up per leaning line end, plus a little for an orphan last word. */
export const splitCost = (lines: string[], widthOf: (s: string) => number): number => {
  const widest = Math.max(...lines.map(widthOf));
  let pen = 0;
  lines.forEach((l, i) => {
    if (i < lines.length - 1) pen += tailPenalty(l.split(/\s+/).pop() ?? '');
  });
  const last = lines[lines.length - 1];
  if (lines.length > 1 && !/\s/.test(last) && last.replace(/[^A-Za-z0-9]/g, '').length <= 3) pen += 0.2;
  return widest * (1 + pen);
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
