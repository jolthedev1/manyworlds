// Shared helpers for render.mjs and stills.mjs.
import {bundle} from '@remotion/bundler';
import fs from 'node:fs';
import path from 'node:path';
import {fileURLToPath} from 'node:url';
import {findBrowser} from './browser.mjs';

export const ROOT = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '..');
// REMOTION_BROWSER overrides; otherwise a local headless shell or Chrome is found (scripts/browser.mjs).
export const BROWSER = findBrowser() ?? undefined;

export const KIT_COMPONENTS = [
  'title_card', 'big_number', 'bar_chart', 'line_chart', 'timeline',
  'quote', 'comparison', 'map_pins', 'bullet_list',
  // v1.1
  'headline', 'document', 'news_card', 'ticker', 'route_map', 'lower_third', 'number_callout',
  // v2: Manim-rendered mechanism clip (props.clip)
  'mechanism',
  // v2.5 Stage
  'hero_number', 'portrait_frame', 'portrait_roster', 'photo_prop', 'doc_quote', 'name_wall', 'illustration_plate',
  // v2.7
  'money_pipe',
  'spine_diagram',
  // v2.9 number moves
  'running_ledger', 'scale_chart', 'unit_grid', 'macro_insert',
  // v3.3 the date a line says; the story's record
  'calendar', 'case_file',
];

const SYNC_EVENTS = ['land', 'highlight', 'reveal', 'hit'];
const MEDIA_PROP_KEYS = ['background_src', 'map_src', 'clip', 'src', 'thumb_src'];

/** v2.5: media nested in Stage props (roster people, a name wall's portrait). */
function nestedMedia(props) {
  const out = [];
  for (const p of Array.isArray(props?.people) ? props.people : []) if (p?.src) out.push(p.src);
  if (props?.portrait?.src) out.push(props.portrait.src);
  // v2.6: an illustration plate's depth layers
  for (const l of Array.isArray(props?.layers) ? props.layers : []) if (l?.src) out.push(l.src);
  return out;
}

/** Parse `positional... --flag value --bool` style args. */
export function parseArgs(argv) {
  const pos = [];
  const flags = {};
  for (let i = 0; i < argv.length; i++) {
    const a = argv[i];
    if (a.startsWith('--')) {
      const key = a.slice(2);
      const next = argv[i + 1];
      if (next !== undefined && !next.startsWith('--')) {
        flags[key] = next;
        i++;
      } else flags[key] = true;
    } else pos.push(a);
  }
  return {pos, flags};
}

/** Read and sanity-check a RenderPlan. Throws with a readable message on hard errors. */
export function loadPlan(planPath, publicDir) {
  const plan = JSON.parse(fs.readFileSync(planPath, 'utf8'));
  const errors = [];
  for (const k of ['fps', 'width', 'height', 'duration_frames']) {
    if (!Number.isInteger(plan[k]) || plan[k] <= 0) errors.push(`plan.${k} must be a positive integer`);
  }
  if (!Array.isArray(plan.beats) || plan.beats.length === 0) errors.push('plan.beats is empty');
  const media = [];
  for (const b of plan.beats ?? []) {
    if (!Number.isInteger(b.start_frame) || !Number.isInteger(b.duration_frames) || b.duration_frames <= 0)
      errors.push(`beat ${b.id}: bad start_frame/duration_frames`);
    if (b.kind === 'graphic') {
      const c = b.graphic?.component;
      if (!KIT_COMPONENTS.includes(c)) errors.push(`beat ${b.id}: unknown graphic component ${JSON.stringify(c)}`);
      for (const k of MEDIA_PROP_KEYS) if (b.graphic?.props?.[k]) media.push([b.id, b.graphic.props[k]]);
      for (const src of nestedMedia(b.graphic?.props)) media.push([b.id, src]);
      if (b.backdrop) {
        if (!['image', 'video'].includes(b.backdrop.kind)) errors.push(`beat ${b.id}: backdrop.kind must be image|video`);
        if (!b.backdrop.src) errors.push(`beat ${b.id}: backdrop without src`);
        else media.push([`${b.id} backdrop`, b.backdrop.src]);
        const dim = b.backdrop.dim ?? 0.55;
        if (!(dim >= 0 && dim <= 0.95)) errors.push(`beat ${b.id}: backdrop.dim must be 0..0.95`);
        const blur = b.backdrop.blur ?? 0;
        if (!(blur >= 0 && blur <= 24)) errors.push(`beat ${b.id}: backdrop.blur must be 0..24`);
      }
    } else if (b.kind === 'image' || b.kind === 'video') {
      if (!b.src) errors.push(`beat ${b.id}: ${b.kind} beat without src`);
      else media.push([b.id, b.src]);
      if (b.backdrop) console.warn(`[plan] beat ${b.id}: backdrop is ignored on ${b.kind} beats (graphic beats only)`);
    } else errors.push(`beat ${b.id}: unknown kind ${JSON.stringify(b.kind)}`);
    (b.graphic_overlays ?? []).forEach((o, k) => {
      const where = `beat ${b.id} graphic_overlays[${k}]`;
      if (!KIT_COMPONENTS.includes(o?.component)) errors.push(`${where}: unknown component ${JSON.stringify(o?.component)}`);
      const sf = o?.start_frame ?? 0;
      if (!Number.isInteger(sf) || sf < 0 || sf >= b.duration_frames) errors.push(`${where}: start_frame must be an integer in 0..${b.duration_frames - 1}`);
      if (o?.duration_frames !== undefined && o?.duration_frames !== null && (!Number.isInteger(o.duration_frames) || o.duration_frames <= 0))
        errors.push(`${where}: duration_frames must be a positive integer or null`);
      for (const key of MEDIA_PROP_KEYS) if (o?.props?.[key]) media.push([where, o.props[key]]);
    });
    (b.sync ?? []).forEach((s, k) => {
      if (!SYNC_EVENTS.includes(s?.event)) errors.push(`beat ${b.id} sync[${k}]: unknown event ${JSON.stringify(s?.event)}`);
      if (!Number.isInteger(s?.frame) || s.frame < 0) errors.push(`beat ${b.id} sync[${k}]: frame must be a non-negative integer`);
      else if (s.frame >= b.duration_frames) console.warn(`[plan] beat ${b.id} sync[${k}] frame ${s.frame} is past the beat end (${b.duration_frames})`);
    });
  }
  if (plan.caption_style !== undefined && !['clean', 'word_highlight'].includes(plan.caption_style))
    errors.push(`caption_style must be clean|word_highlight, got ${JSON.stringify(plan.caption_style)}`);
  for (const a of plan.audio ?? []) media.push(['audio', a.src]);
  for (const [id, src] of media) {
    if (/^(https?:|data:)/.test(src)) continue;
    if (!fs.existsSync(path.join(publicDir, src))) errors.push(`${id}: file not found in public dir: ${src}`);
  }
  // v2.6 motion: a carry needs the scene right before it; sequences list known beats (the renderer falls
  // back to plain cuts on anything odd, so these are warnings, not errors)
  const ids = new Set((plan.beats ?? []).map((b) => b.id));
  for (const s of plan.sequences ?? []) {
    const unknown = (s?.beats ?? []).filter((x) => !ids.has(x));
    if (unknown.length) console.warn(`[plan] sequence ${s?.id}: unknown beats ${unknown.join(', ')} (ignored)`);
  }
  if (errors.length) throw new Error(`Invalid render plan ${planPath}:\n  - ${errors.join('\n  - ')}`);
  return plan;
}

// The vendored OFL fonts live in renderer/public/fonts; a run's own public dir links to them so
// the style card's typefaces load whatever folder the media is served from.
function linkFonts(publicDir) {
  const own = path.join(ROOT, 'public', 'fonts');
  const target = path.join(publicDir, 'fonts');
  if (path.resolve(publicDir) === path.join(ROOT, 'public') || fs.existsSync(target) || !fs.existsSync(own)) return;
  try {
    fs.symlinkSync(own, target, 'dir');
  } catch {
    fs.cpSync(own, target, {recursive: true});
  }
}

export async function bundleProject(publicDir) {
  linkFonts(publicDir);
  const serveUrl = await bundle({
    entryPoint: path.join(ROOT, 'src', 'index.ts'),
    publicDir,
    onProgress: () => {},
  });
  // Remotion leaves every bundle (a copy of the public dir: ~300 MB for an episode) in the OS temp dir. 13 GB of
  // them filled the disk on 2026-12-18. Remove this process's bundle when it exits (STUDIO_KEEP_BUNDLE=1 keeps it).
  if (!process.env.STUDIO_KEEP_BUNDLE && path.basename(serveUrl).startsWith('remotion-webpack-bundle-')) {
    process.on('exit', () => {
      try {
        fs.rmSync(serveUrl, {recursive: true, force: true});
      } catch {
        // best effort: a temp dir we cannot remove is the OS's to clean
      }
    });
  }
  return serveUrl;
}
