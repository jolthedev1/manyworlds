import {Config} from '@remotion/cli/config';

// Never let Remotion download a browser: use the preinstalled headless shell.
Config.setBrowserExecutable(
  '/opt/pw-browsers/chromium_headless_shell-1243/chrome-headless-shell-linux64/chrome-headless-shell',
);
Config.setVideoImageFormat('jpeg');
Config.setConcurrency(3);
Config.setEntryPoint('src/index.ts');
