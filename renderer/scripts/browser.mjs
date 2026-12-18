// Which Chrome Remotion drives. Never lets Remotion download one when a local browser exists.
//   1. REMOTION_BROWSER=/path/to/chrome (or chrome-headless-shell), if set;
//   2. the newest Playwright headless shell under PLAYWRIGHT_BROWSERS_PATH, /opt/pw-browsers or ~/.cache/ms-playwright;
//   3. a system Chrome or Chromium on the usual paths.
// Returns null when none is found; Remotion then falls back to its own browser handling.
import fs from 'node:fs';
import os from 'node:os';
import path from 'node:path';

const SHELLS = [
  ['chrome-headless-shell-linux64', 'chrome-headless-shell'],
  ['chrome-headless-shell-mac-arm64', 'chrome-headless-shell'],
  ['chrome-headless-shell-mac-x64', 'chrome-headless-shell'],
  ['chrome-headless-shell-win64', 'chrome-headless-shell.exe'],
];
const SYSTEM = [
  '/usr/bin/google-chrome', '/usr/bin/google-chrome-stable', '/usr/bin/chromium', '/usr/bin/chromium-browser',
  '/Applications/Google Chrome.app/Contents/MacOS/Google Chrome',
  '/Applications/Chromium.app/Contents/MacOS/Chromium',
];

function playwrightShell(root) {
  let dirs;
  try {
    dirs = fs.readdirSync(root).filter((d) => /^chromium_headless_shell-\d+$/.test(d));
  } catch {
    return null;
  }
  dirs.sort((a, b) => Number(b.split('-')[1]) - Number(a.split('-')[1]));
  for (const d of dirs) {
    for (const parts of SHELLS) {
      const p = path.join(root, d, ...parts);
      if (fs.existsSync(p)) return p;
    }
  }
  return null;
}

export function findBrowser(env = process.env) {
  if (env.REMOTION_BROWSER) return env.REMOTION_BROWSER;
  const roots = [env.PLAYWRIGHT_BROWSERS_PATH, '/opt/pw-browsers', path.join(os.homedir(), '.cache', 'ms-playwright'),
    path.join(os.homedir(), 'Library', 'Caches', 'ms-playwright')].filter(Boolean);
  for (const r of roots) {
    const p = playwrightShell(r);
    if (p) return p;
  }
  return SYSTEM.find((p) => fs.existsSync(p)) ?? null;
}
