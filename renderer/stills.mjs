#!/usr/bin/env node
// Usage: node stills.mjs <plan.json> <outdir> [--public <dir>] [--at 0.85] [--graphics-only]
// Renders one PNG per beat at fraction `--at` of the beat (after entrances settle),
// or, with --frames 10,250,600, exactly those frames (frame-NNNNN.png).
// --geometry <geo.json> also writes, for every still, the geometry sidecar of renderer/geometry_qc.mjs (glyph boxes,
// what is painted over each glyph, clipped / off-frame text) keyed by frame; studio.editorial.geometry_qc reads it.
import {openBrowser, renderStill, selectComposition} from '@remotion/renderer';
import fs from 'node:fs';
import path from 'node:path';
import {hookGeometry} from './geometry_qc.mjs';
import {BROWSER, ROOT, bundleProject, loadPlan, parseArgs} from './scripts/common.mjs';

async function main() {
  const {pos, flags} = parseArgs(process.argv.slice(2));
  if (pos.length < 2) {
    console.error('usage: node stills.mjs <plan.json> <outdir> [--public <dir>] [--at 0.85] [--graphics-only] [--frames 10,250] [--geometry <geo.json>]');
    process.exit(2);
  }
  const [planPath, outDir] = pos.map((p) => path.resolve(p));
  const publicDir = path.resolve(typeof flags.public === 'string' ? flags.public : path.join(ROOT, 'public'));
  const at = flags.at !== undefined ? parseFloat(flags.at) : 0.85;
  const plan = loadPlan(planPath, publicDir);
  fs.mkdirSync(outDir, {recursive: true});

  const serveUrl = await bundleProject(publicDir);
  const composition = await selectComposition({serveUrl, id: 'Video', inputProps: plan, browserExecutable: BROWSER, logLevel: 'error'});
  // --geometry: one shared browser whose pages report their geometry before they close
  const geoPath = typeof flags.geometry === 'string' ? path.resolve(flags.geometry) : null;
  const browser = geoPath ? await openBrowser('chrome', {browserExecutable: BROWSER, logLevel: 'error'}) : null;
  const geo = browser ? hookGeometry(browser, plan.width, plan.height) : null;
  const geoResult = {width: plan.width, height: plan.height, frames: {}, errors: {}, files: {}};
  const extra = browser ? {puppeteerInstance: browser} : {};
  const still = async (frame, name, opts) => {
    if (geo) geo.want = true;
    await renderStill({...opts, ...extra});
    if (geo) {
      const g = geo.take();
      if (g.geometry) geoResult.frames[frame] = g.geometry;
      else geoResult.errors[frame] = g.error ?? 'no geometry';
      geoResult.files[frame] = name;
    }
  };
  try {
    await renderAll(plan, flags, at, outDir, composition, serveUrl, still);
  } finally {
    if (browser) await browser.close({silent: true}).catch(() => undefined);
  }
  if (geoPath) {
    fs.writeFileSync(geoPath, JSON.stringify(geoResult));
    console.log(`[stills] geometry ${Object.keys(geoResult.frames).length} frames -> ${geoPath}`);
  }
}

async function renderAll(plan, flags, at, outDir, composition, serveUrl, still) {
  if (typeof flags.frames === 'string') {
    for (const f of flags.frames.split(',').map((x) => parseInt(x, 10))) {
      const name = `frame-${String(f).padStart(5, '0')}.png`;
      await still(f, name, {composition, serveUrl, frame: f, output: path.join(outDir, name), inputProps: plan, imageFormat: 'png', browserExecutable: BROWSER, logLevel: 'error'});
      console.log(`[stills] ${name}`);
    }
    return;
  }
  for (const b of plan.beats) {
    if (flags['graphics-only'] && b.kind !== 'graphic') continue;
    const frame = b.start_frame + Math.min(b.duration_frames - 1, Math.round(b.duration_frames * at));
    const name = `${b.id}-${b.kind === 'graphic' ? b.graphic.component : b.kind}.png`;
    await still(frame, name, {
      composition,
      serveUrl,
      frame,
      output: path.join(outDir, name),
      inputProps: plan,
      imageFormat: 'png',
      browserExecutable: BROWSER,
    logLevel: 'error',
    });
    console.log(`[stills] ${name} (frame ${frame})`);
  }
}

main().catch((err) => {
  console.error(`[stills] FAILED: ${err?.stack ?? err}`);
  process.exit(1);
});
