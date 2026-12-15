#!/usr/bin/env node
// Usage: node render.mjs <plan.json> <out.mp4> [--public <dir>] [--concurrency N] [--crf N] [--scale F] [--frames A-B]
import {renderMedia, selectComposition} from '@remotion/renderer';
import fs from 'node:fs';
import os from 'node:os';
import path from 'node:path';
import {BROWSER, ROOT, bundleProject, loadPlan, parseArgs} from './scripts/common.mjs';

async function main() {
  const {pos, flags} = parseArgs(process.argv.slice(2));
  if (pos.length < 2) {
    console.error('usage: node render.mjs <plan.json> <out.mp4> [--public <dir>] [--concurrency N] [--crf N] [--scale F] [--frames A-B]');
    process.exit(2);
  }
  const [planPath, outPath] = pos.map((p) => path.resolve(p));
  const publicDir = path.resolve(typeof flags.public === 'string' ? flags.public : path.join(ROOT, 'public'));
  // default: every core but one (the encoder needs it); 3 on a 4-core machine, as before
  const cores = (os.availableParallelism?.() ?? os.cpus().length) || 4;
  const concurrency = Math.min(8, Math.max(1, parseInt(flags.concurrency ?? String(cores - 1), 10)));
  const crf = flags.crf !== undefined ? parseInt(flags.crf, 10) : 18;
  // previews: --scale 0.5 renders a quarter of the pixels (several times faster); --frames 300-600 a slice
  const scale = flags.scale !== undefined ? parseFloat(flags.scale) : 1;
  const frameRange = typeof flags.frames === 'string' ? flags.frames.split('-').map((n) => parseInt(n, 10)) : null;

  const plan = loadPlan(planPath, publicDir);
  fs.mkdirSync(path.dirname(outPath), {recursive: true});
  const t0 = Date.now();
  const secs = () => ((Date.now() - t0) / 1000).toFixed(1);

  console.log(`[render] ${plan.video_id}: ${plan.beats.length} beats, ${plan.duration_frames} frames @ ${plan.fps} fps (${plan.width}x${plan.height})`);
  const serveUrl = await bundleProject(publicDir);
  console.log(`[render] bundled in ${secs()}s`);

  const composition = await selectComposition({
    serveUrl,
    id: 'Video',
    inputProps: plan,
    browserExecutable: BROWSER,
    logLevel: 'error',
  });

  let lastPct = -1;
  await renderMedia({
    composition,
    serveUrl,
    codec: 'h264',
    crf,
    pixelFormat: 'yuv420p',
    imageFormat: 'jpeg',
    jpegQuality: 92,
    audioCodec: 'aac',
    outputLocation: outPath,
    inputProps: plan,
    concurrency,
    scale,
    ...(frameRange ? {frameRange} : {}),
    browserExecutable: BROWSER,
    logLevel: 'error',
    chromiumOptions: {gl: 'swangle'},
    onProgress: ({progress, renderedFrames, encodedFrames}) => {
      const pct = Math.floor(progress * 10) * 10;
      if (pct !== lastPct) {
        lastPct = pct;
        console.log(`[render] ${String(pct).padStart(3)}%  rendered ${renderedFrames}/${composition.durationInFrames}, encoded ${encodedFrames}  ${secs()}s`);
      }
    },
  });
  console.log(`[render] done in ${secs()}s -> ${outPath}`);
}

main().catch((err) => {
  console.error(`[render] FAILED: ${err?.stack ?? err}`);
  process.exit(1);
});
