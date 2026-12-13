#!/usr/bin/env node
// Usage: node stills.mjs <plan.json> <outdir> [--public <dir>] [--at 0.85] [--graphics-only]
// Renders one PNG per beat at fraction `--at` of the beat (after entrances settle),
// or, with --frames 10,250,600, exactly those frames (frame-NNNNN.png).
import {renderStill, selectComposition} from '@remotion/renderer';
import fs from 'node:fs';
import path from 'node:path';
import {BROWSER, ROOT, bundleProject, loadPlan, parseArgs} from './scripts/common.mjs';

async function main() {
  const {pos, flags} = parseArgs(process.argv.slice(2));
  if (pos.length < 2) {
    console.error('usage: node stills.mjs <plan.json> <outdir> [--public <dir>] [--at 0.85] [--graphics-only]');
    process.exit(2);
  }
  const [planPath, outDir] = pos.map((p) => path.resolve(p));
  const publicDir = path.resolve(typeof flags.public === 'string' ? flags.public : path.join(ROOT, 'public'));
  const at = flags.at !== undefined ? parseFloat(flags.at) : 0.85;
  const plan = loadPlan(planPath, publicDir);
  fs.mkdirSync(outDir, {recursive: true});

  const serveUrl = await bundleProject(publicDir);
  const composition = await selectComposition({serveUrl, id: 'Video', inputProps: plan, browserExecutable: BROWSER, logLevel: 'error'});
  if (typeof flags.frames === 'string') {
    for (const f of flags.frames.split(',').map((x) => parseInt(x, 10))) {
      const name = `frame-${String(f).padStart(5, '0')}.png`;
      await renderStill({composition, serveUrl, frame: f, output: path.join(outDir, name), inputProps: plan, imageFormat: 'png', browserExecutable: BROWSER, logLevel: 'error'});
      console.log(`[stills] ${name}`);
    }
    return;
  }
  for (const b of plan.beats) {
    if (flags['graphics-only'] && b.kind !== 'graphic') continue;
    const frame = b.start_frame + Math.min(b.duration_frames - 1, Math.round(b.duration_frames * at));
    const name = `${b.id}-${b.kind === 'graphic' ? b.graphic.component : b.kind}.png`;
    await renderStill({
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
