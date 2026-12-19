#!/usr/bin/env node
// QC layout sidecar: node layout.mjs <plan.json> <out.json> --frames 120,480,... [--public <dir>]
// Renders each frame once with the plan's `qc_layout` probe on (src/qc/LayoutProbe.tsx) and writes
// {"width", "height", "frames": {"<frame>": [text boxes...]}}: every visible text node with its box and rendered px
// size. One browser for all frames; frames are small JPEGs thrown away. studio.editorial.layout_qc reads the file.
// With --geometry <geo.json> the same renders also write the geometry sidecar (renderer/geometry_qc.mjs: glyph
// boxes, what is painted over each glyph, clipped / off-frame / overflowing text), read by studio.editorial.geometry_qc.
import {openBrowser, renderStill, selectComposition} from '@remotion/renderer';
import fs from 'node:fs';
import os from 'node:os';
import path from 'node:path';
import {hookGeometry} from './geometry_qc.mjs';
import {BROWSER, ROOT, bundleProject, loadPlan, parseArgs} from './scripts/common.mjs';

async function main() {
  const {pos, flags} = parseArgs(process.argv.slice(2));
  if (pos.length < 2 || typeof flags.frames !== 'string') {
    console.error('usage: node layout.mjs <plan.json> <out.json> --frames 10,250,600 [--public <dir>] [--geometry <geo.json>]');
    process.exit(2);
  }
  const [planPath, outPath] = pos.map((p) => path.resolve(p));
  const publicDir = path.resolve(typeof flags.public === 'string' ? flags.public : path.join(ROOT, 'public'));
  const plan = {...loadPlan(planPath, publicDir), qc_layout: true};
  const frames = [...new Set(flags.frames.split(',').map((x) => parseInt(x, 10)).filter((x) => Number.isInteger(x) && x >= 0))];
  const serveUrl = await bundleProject(publicDir);
  const browser = await openBrowser('chrome', {browserExecutable: BROWSER, logLevel: 'error'});
  const result = {width: plan.width, height: plan.height, frames: {}, errors: {}};
  const geoPath = typeof flags.geometry === 'string' ? path.resolve(flags.geometry) : null;
  const geo = geoPath ? hookGeometry(browser, plan.width, plan.height) : null;
  const geoResult = {width: plan.width, height: plan.height, frames: {}, errors: {}, ms: 0};
  const t0 = Date.now();
  const tmp = fs.mkdtempSync(path.join(os.tmpdir(), 'qc-layout-'));
  try {
    const composition = await selectComposition({serveUrl, id: 'Video', inputProps: plan, puppeteerInstance: browser, logLevel: 'error'});
    for (const f of frames) {
      let got = null;
      const onBrowserLog = (log) => {
        const t = String(log.text ?? '');
        if (t.startsWith('QC_LAYOUT ')) {
          try {
            const d = JSON.parse(t.slice('QC_LAYOUT '.length));
            if (d.frame === f) got = d.texts;
          } catch (e) {
            result.errors[f] = `bad probe json: ${e}`;
          }
        } else if (t.startsWith('QC_LAYOUT_ERROR')) result.errors[f] = t;
      };
      if (geo) geo.want = true;
      try {
        await renderStill({composition, serveUrl, frame: f, output: path.join(tmp, 'f.jpeg'), inputProps: plan, imageFormat: 'jpeg',
          jpegQuality: 40, puppeteerInstance: browser, onBrowserLog, logLevel: 'error'});
      } catch (e) {
        result.errors[f] = String(e?.message ?? e).slice(0, 300);
      }
      if (geo) {
        const g = geo.take();
        if (g.geometry) geoResult.frames[f] = g.geometry;
        else geoResult.errors[f] = g.error ?? result.errors[f] ?? 'no geometry';
      }
      if (got) result.frames[f] = got;
      else if (!result.errors[f]) result.errors[f] = 'the probe logged nothing';
      if (flags.verbose) console.log(`[layout] frame ${f}: ${got ? got.length : 0} text boxes`);
    }
  } finally {
    await browser.close({silent: true}).catch(() => undefined);
    fs.rmSync(tmp, {recursive: true, force: true});
  }
  fs.writeFileSync(outPath, JSON.stringify(result));
  if (geoPath) {
    geoResult.ms = Date.now() - t0;
    fs.writeFileSync(geoPath, JSON.stringify(geoResult));
    console.log(`[layout] geometry ${Object.keys(geoResult.frames).length}/${frames.length} frames -> ${geoPath}`);
  }
  console.log(`[layout] ${Object.keys(result.frames).length}/${frames.length} frames -> ${outPath}`);
}

main().catch((err) => {
  console.error(`[layout] FAILED: ${err?.stack ?? err}`);
  process.exit(1);
});
