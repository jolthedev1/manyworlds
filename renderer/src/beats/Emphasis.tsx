import React from 'react';
import {Easing, interpolate, useCurrentFrame} from 'remotion';
import {overFootage, useTheme} from '../kit/theme';
import {RenderEmphasis} from '../types';

/**
 * v1.2 editorial emphasis: a phrase set as type at the moment it is spoken. The editor
 * chose the moment (a key number, a reveal); the preset comes from the property's style card.
 * Words appear as they are said; the key word carries the accent. Sparing by design.
 */
type Preset = {
  font: 'heading' | 'body' | 'numeric';
  size: number; // px at 1080p
  keyScale: number;
  weight: number;
  upper: boolean;
  tracking: string;
  plate: 'none' | 'bar' | 'block';
  keyStyle: 'color' | 'underline' | 'marker';
  enter: 'rise' | 'wipe' | 'pop';
};

const PRESETS: Record<string, Preset> = {
  // quiet, cinematic: small caps-ish lower-left, accent rule, rises in
  documentary: {font: 'body', size: 46, keyScale: 1.0, weight: 500, upper: false, tracking: '0.01em', plate: 'bar', keyStyle: 'color', enter: 'rise'},
  // print-like serif, key word underlined by a drawn stroke
  editorial: {font: 'heading', size: 54, keyScale: 1.0, weight: 600, upper: false, tracking: '-0.01em', plate: 'none', keyStyle: 'underline', enter: 'wipe'},
  // hand-made feel: chunky, key word on a marker swipe, pops
  playful: {font: 'heading', size: 64, keyScale: 1.12, weight: 800, upper: false, tracking: '0', plate: 'none', keyStyle: 'marker', enter: 'pop'},
  // diagrammatic sans, all caps, block plate
  clean: {font: 'body', size: 38, keyScale: 1.0, weight: 700, upper: true, tracking: '0.08em', plate: 'block', keyStyle: 'color', enter: 'wipe'},
  // big kinetic type, numbers scale up
  kinetic: {font: 'heading', size: 84, keyScale: 1.25, weight: 800, upper: true, tracking: '-0.02em', plate: 'none', keyStyle: 'color', enter: 'pop'},
};

export const presetFor = (id: string): Preset => PRESETS[id] ?? PRESETS.documentary;

export const EmphasisCaptions: React.FC<{events: RenderEmphasis[]; preset: string}> = ({events, preset}) => {
  const frame = useCurrentFrame();
  const {type, palette, u} = useTheme();
  const ev = events.find((e) => frame >= e.start_frame && frame < e.end_frame);
  if (!ev || !ev.words?.length) return null;
  const p = presetFor(preset);
  const fam = p.font === 'heading' ? type.heading : p.font === 'numeric' && ev.kind === 'number' ? type.numeric : type.body;
  const out = interpolate(frame, [ev.end_frame - 8, ev.end_frame], [1, 0], {extrapolateLeft: 'clamp', extrapolateRight: 'clamp'});
  const pos = ev.position ?? 'lower_left';
  const place: React.CSSProperties =
    pos === 'center'
      ? {top: 0, bottom: 0, left: 0, right: 0, alignItems: 'center', justifyContent: 'center'}
      : pos === 'upper_left'
        ? {top: 110 * u, left: 120 * u, right: 120 * u}
        : pos === 'lower_center'
          ? {bottom: 120 * u, left: 0, right: 0, justifyContent: 'center'}
          : {bottom: 120 * u, left: 120 * u, right: 400 * u};
  const barIn = interpolate(frame, [ev.start_frame, ev.start_frame + 10], [0, 1], {
    extrapolateLeft: 'clamp',
    extrapolateRight: 'clamp',
    easing: Easing.out(Easing.cubic),
  });
  return (
    <div data-qc="caption" style={{position: 'absolute', display: 'flex', opacity: out, ...place}}>
      <div
        style={{
          display: 'flex',
          alignItems: 'stretch',
          gap: 20 * u,
          ...(p.plate === 'block' ? {background: 'rgba(8,9,11,0.78)', padding: `${14 * u}px ${24 * u}px`} : {}),
          // v2.1: a soft scrim so a callout holds over any picture (a bright or same-hue area under it)
          ...(p.plate === 'bar'
            ? {background: 'radial-gradient(ellipse 85% 120% at 20% 60%, rgba(8,9,11,0.62), rgba(8,9,11,0) 72%)',
               padding: `${18 * u}px ${48 * u}px ${18 * u}px ${22 * u}px`, marginLeft: -22 * u}
            : {}),
        }}
      >
        {p.plate === 'bar' ? (
          <div style={{width: 5 * u, background: palette.accent, transform: `scaleY(${barIn})`, transformOrigin: 'top'}} />
        ) : null}
        <div
          style={{
            fontFamily: fam,
            fontSize: p.size * u,
            fontWeight: p.weight,
            letterSpacing: p.tracking,
            textTransform: p.upper ? 'uppercase' : 'none',
            lineHeight: 1.15,
            color: overFootage(palette),
            textShadow: p.plate === 'block' ? 'none' : `0 ${2 * u}px ${16 * u}px rgba(0,0,0,0.65)`,
            textWrap: 'balance',
            maxWidth: 1200 * u,
          }}
        >
          {ev.words.map((w, i) => {
            const t = interpolate(frame, [w.start_frame - 2, w.start_frame + 5], [0, 1], {
              extrapolateLeft: 'clamp',
              extrapolateRight: 'clamp',
              easing: Easing.out(Easing.cubic),
            });
            const enter =
              p.enter === 'rise'
                ? {transform: `translateY(${(1 - t) * 14 * u}px)`}
                : p.enter === 'pop'
                  ? {transform: `scale(${0.85 + 0.15 * t})`}
                  : {clipPath: `inset(-0.3em ${(1 - t) * 100}% -0.4em -0.2em)`};
            const key = Boolean(w.key);
            const swipe = interpolate(frame, [w.end_frame, w.end_frame + 8], [0, 1], {extrapolateLeft: 'clamp', extrapolateRight: 'clamp'});
            return (
              <React.Fragment key={i}>
                <span
                  style={{
                    display: 'inline-block',
                    position: 'relative',
                    opacity: t,
                    ...enter,
                    // v2.1: a key figure in a number event is the point of the moment: set it large, in the heading face
                    fontSize: key ? `${p.keyScale * (ev.kind === 'number' ? 2.3 : 1)}em` : undefined,
                    ...(key && ev.kind === 'number' ? {fontFamily: type.heading, fontWeight: 700, letterSpacing: '-0.02em'} : {}),
                    color: key && p.keyStyle === 'color' ? palette.accent : key && p.keyStyle === 'marker' ? palette.background : undefined,
                    textShadow: key && p.keyStyle === 'marker' ? 'none' : undefined,
                  }}
                >
                  {key && p.keyStyle === 'marker' ? (
                    <span
                      style={{
                        position: 'absolute',
                        left: '-0.1em',
                        right: '-0.1em',
                        top: '8%',
                        bottom: '-2%',
                        background: palette.accent,
                        opacity: 0.95,
                        zIndex: -1,
                        transform: `scaleX(${swipe})`,
                        transformOrigin: 'left',
                        borderRadius: '0.15em',
                      }}
                    />
                  ) : null}
                  {w.text}
                  {key && p.keyStyle === 'underline' ? (
                    <span
                      style={{
                        position: 'absolute',
                        left: 0,
                        right: 0,
                        bottom: '-0.08em',
                        height: Math.max(2, 4 * u),
                        background: palette.accent,
                        transform: `scaleX(${swipe})`,
                        transformOrigin: 'left',
                      }}
                    />
                  ) : null}
                </span>
                {i < ev.words.length - 1 ? ' ' : ''}
              </React.Fragment>
            );
          })}
        </div>
      </div>
    </div>
  );
};
