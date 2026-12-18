import {Config} from '@remotion/cli/config';
import {findBrowser} from './scripts/browser.mjs';

// Use a local browser (REMOTION_BROWSER, a Playwright headless shell, or system Chrome) rather than downloading one.
const browser = findBrowser();
if (browser) Config.setBrowserExecutable(browser);
Config.setVideoImageFormat('jpeg');
Config.setConcurrency(3);
Config.setEntryPoint('src/index.ts');
