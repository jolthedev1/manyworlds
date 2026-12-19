// Usage: node scripts/probe_html.mjs <page.html> [width height]
// Runs geometry_qc's pageGeometry on a static page (no Remotion bundle) and prints the geometry JSON: the probe's
// own tests build a page with a known clip, an off-frame glyph and a display glyph whose font box overruns its ink.
import {openBrowser} from '@remotion/renderer';
import path from 'node:path';
import {pathToFileURL} from 'node:url';
import {pageGeometry} from '../geometry_qc.mjs';
import {BROWSER} from './common.mjs';

const [file, w = '1920', h = '1080'] = process.argv.slice(2);
const W = Number(w);
const H = Number(h);
const browser = await openBrowser('chrome', {browserExecutable: BROWSER, logLevel: 'error'});
try {
  const page = await browser.newPage({context: () => null, logLevel: 'error', indent: false, pageIndex: 0, onBrowserLog: null,
    onLog: () => undefined});
  await page.setViewport({width: W, height: H, deviceScaleFactor: 1});
  await page.goto({url: pathToFileURL(path.resolve(file)).href, timeout: 30000, options: {}});
  await page.evaluate(() => document.fonts.ready);
  const geo = await page.evaluate(pageGeometry, W, H);
  process.stdout.write(JSON.stringify(geo));
} finally {
  await browser.close({silent: true});
}
