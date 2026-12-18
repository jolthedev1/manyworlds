#!/usr/bin/env node
// Segment renderer: one bundle, many frame ranges of the SAME full composition, video only.
// Usage: node render_segments.mjs <job.json>
//   job = {plan, public, concurrency?, crf?, scale?, segments: [{id, frames: [first, last], out}]}
// Each segment is renderMedia() over the whole plan with frameRange, so every frame is computed exactly as a
// full render computes it (prev/next beats, carries, worlds, captions, chrome): a boundary can fall anywhere
// and the joined video matches a full render frame for frame. Audio is muted here; studio.run.segments muxes
// the mixed track once after the ffmpeg concat. Progress lines are JSON on stdout.
import {renderMedia, selectComposition} from '@remotion/renderer';
import fs from 'node:fs';
import os from 'node:os';
import path from 'node:path';
import {BROWSER, bundleProject, loadPlan} from './scripts/common.mjs';

async function main() {
  const jobPath = process.argv[2];
  if (!jobPath) {
    console.error('usage: node render_segments.mjs <job.json>');
    process.exit(2);
  }
  const job = JSON.parse(fs.readFileSync(jobPath, 'utf8'));
  const publicDir = path.resolve(job.public);
  const plan = loadPlan(path.resolve(job.plan), publicDir);
  const cores = (os.availableParallelism?.() ?? os.cpus().length) || 4;
  const concurrency = Math.min(8, Math.max(1, parseInt(job.concurrency ?? String(cores - 1), 10)));
  const crf = job.crf ?? 18;
  const scale = job.scale ?? 1;
  const t0 = Date.now();
  const say = (o) => console.log(JSON.stringify({t: +((Date.now() - t0) / 1000).toFixed(2), ...o}));

  const serveUrl = await bundleProject(publicDir);
  say({event: 'bundled'});
  const composition = await selectComposition({serveUrl, id: 'Video', inputProps: plan, browserExecutable: BROWSER, logLevel: 'error'});

  for (const seg of job.segments) {
    const s0 = Date.now();
    fs.mkdirSync(path.dirname(seg.out), {recursive: true});
    await renderMedia({
      composition,
      serveUrl,
      codec: 'h264',
      crf,
      pixelFormat: 'yuv420p',
      imageFormat: 'jpeg',
      jpegQuality: 92,
      muted: true,
      outputLocation: seg.out,
      inputProps: plan,
      concurrency,
      scale,
      frameRange: seg.frames,
      browserExecutable: BROWSER,
      logLevel: 'error',
      chromiumOptions: {gl: 'swangle'},
    });
    say({event: 'segment', id: seg.id, frames: seg.frames, seconds: +((Date.now() - s0) / 1000).toFixed(2)});
  }
  say({event: 'done'});
}

main().catch((err) => {
  console.error(`[render_segments] FAILED: ${err?.stack ?? err}`);
  process.exit(1);
});
