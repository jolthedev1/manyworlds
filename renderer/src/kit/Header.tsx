import React from 'react';
import {Kicker, Rise, WordReveal, estLines} from './common';
import {useTheme} from './theme';

/** v2.4 header metrics (1920x1080 units). Titles are 80 px and may span the full content width. top 100 (was 70):
 *  under the camera's 4.5% push-in a kicker at 70 rode up into the stage chapter tag (salad-oil route maps and
 *  comparisons: "Q5" printed over "05 Q5"). */
export const HEADER = {left: 140, top: 100, maxWidth: 1640, kicker: 30, kickerGap: 14, title: 80, titleLead: 1.04, subtitle: 34};

/**
 * Lowest y (1080 units) the header occupies, so a chart can start its plot right under it instead of
 * at a fixed line (the old fixed 330 left a band of empty paper under one-line titles).
 */
export const headerBottom = (h: {kicker?: string; title?: string; subtitle?: string}, maxWidth = HEADER.maxWidth): number => {
  if (!h.title && !h.subtitle && !h.kicker) return 40;
  let y = HEADER.top;
  if (h.kicker) y += HEADER.kicker * 1.2 + HEADER.kickerGap;
  if (h.title) y += estLines(h.title, HEADER.title, maxWidth, 'serif') * HEADER.title * HEADER.titleLead;
  if (h.subtitle) y += 12 + estLines(h.subtitle, HEADER.subtitle, maxWidth, 'sans') * HEADER.subtitle * 1.35;
  return y;
};

/** Title block shared by charts/lists: kicker, title, subtitle at the top-left. */
export const ChartHeader: React.FC<{
  kicker?: string;
  title?: string;
  subtitle?: string;
  left?: number;
  top?: number;
  maxWidth?: number;
}> = ({kicker, title, subtitle, left = HEADER.left, top = HEADER.top, maxWidth = HEADER.maxWidth}) => {
  const {palette, type, u} = useTheme();
  if (!title && !subtitle && !kicker) return null;
  return (
    <div style={{position: 'absolute', left: left * u, top: top * u, maxWidth: maxWidth * u}}>
      {kicker ? <Kicker text={kicker} quick style={{marginBottom: HEADER.kickerGap * u}} /> : null}
      {title ? (
        <div
          style={{
            fontFamily: type.heading,
            fontSize: HEADER.title * u,
            lineHeight: HEADER.titleLead,
            fontWeight: type.heading_weight ?? 400,
            letterSpacing: type.heading_tracking ?? '-0.01em',
            color: palette.text,
            textWrap: 'balance',
          }}
        >
          {/* v2.4: the title is readable by frame 3, so a hard cut never lands on an empty card */}
          <WordReveal text={title} delay={0} stagger={1} quick />
        </div>
      ) : null}
      {subtitle ? (
        <Rise delay={4} style={{marginTop: 12 * u}}>
          <div style={{fontFamily: type.body, fontSize: HEADER.subtitle * u, color: palette.muted, lineHeight: 1.35}}>
            {subtitle}
          </div>
        </Rise>
      ) : null}
    </div>
  );
};
