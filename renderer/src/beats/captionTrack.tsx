// The burned-in caption track, published to the components: a card's small text (a hero sub, a label) that says
// the same words the caption is saying at that moment is an echo, not information. Was: salad_back u079 set
// "of capital is short" under "$8M" while the caption read "of capital is short".
import React, {createContext, useContext} from 'react';
import {RenderCaption} from '../types';
import {useBeatStart} from '../motion/context';

const Ctx = createContext<RenderCaption[]>([]);

/** Provides the captions that are burned in (pass [] when captions are off: nothing then echoes). */
export const CaptionTrackProvider: React.FC<{captions: RenderCaption[]; children: React.ReactNode}> = ({captions, children}) => (
  <Ctx.Provider value={captions}>{children}</Ctx.Provider>
);

const norm = (w: string) => w.toLowerCase().replace(/[\u2018\u2019]/g, "'").replace(/[^a-z0-9'$%.]/g, '').replace(/\.$/, '');

/** Share of a text's words that a caption speaks: at or over this, the text is the caption again. */
export const ECHO_SHARE = 0.6;

/** True when most of `text`'s words (ECHO_SHARE, at least two words) are among `spoken`. Pure: the test runs it. */
export const echoesWords = (text: string, spoken: string[]): boolean => {
  const w = String(text ?? '').split(/\s+/).map(norm).filter(Boolean);
  if (w.length < 2) return false;
  const pool = new Set(spoken.map(norm).filter(Boolean));
  return w.filter((x) => pool.has(x)).length / w.length >= ECHO_SHARE;
};

/** The words spoken (captioned) between two absolute frames. */
export const spokenBetween = (captions: RenderCaption[], from: number, to: number): string[] => {
  const out: string[] = [];
  for (const c of captions) {
    if (c.end_frame <= from || c.start_frame >= to) continue;
    const words = Array.isArray(c.words) && c.words.length ? c.words : null;
    if (words) {
      for (const w of words) if (w.end_frame > from && w.start_frame < to) out.push(String(w.text ?? ''));
    } else out.push(...String(c.text ?? '').split(/\s+/));
  }
  return out;
};

/** True when `text` echoes what the captions say during this beat (`duration` frames from the beat's start). */
export const useCaptionEcho = (text: string | undefined, duration: number): boolean => {
  const captions = useContext(Ctx);
  const start = useBeatStart();
  if (!text || !captions.length) return false;
  return echoesWords(text, spokenBetween(captions, start, start + Math.max(1, duration)));
};
