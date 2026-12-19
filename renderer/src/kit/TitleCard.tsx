import React from 'react';
import {AbsoluteFill} from 'remotion';
import {Backdrop, Kicker, PenMark, Plate, Rise, Rule, WordReveal, str, usePen} from './common';
import {useTheme} from './theme';

export type TitleCardProps = {
  title: string;
  subtitle?: string;
  kicker?: string;
  align?: 'center' | 'left';
  background_src?: string;
};

export const TitleCard: React.FC<{props: TitleCardProps; duration: number}> = ({
  props,
  duration,
}) => {
  const {palette, type, u, brand, paper} = useTheme();
  const pen = usePen();
  const title = str(props.title, 'Untitled');
  // v1.9: on a paper brand, "ITEM 02" becomes the channel's chapter mark: a big ledger number, circled.
  const label = (brand?.chapter_label ?? '').trim();
  const m = paper && label ? new RegExp(`^\\s*${label.replace(/[.*+?^${}()|[\]\\]/g, '\\$&')}\\s+(\\d{1,3})\\s*$`, 'i').exec(str(props.kicker)) : null;
  // v2.1: on paper, a background picture becomes a printed plate on the right and the type goes left.
  const plate = paper && props.background_src ? props.background_src : null;
  const align = plate || props.align === 'left' ? 'left' : 'center';
  const long = title.length > 38;
  const fontSize = (plate ? (long ? 84 : 104) : long ? 92 : 124) * u;

  return (
    <Backdrop image={props.background_src} duration={duration} imageOpacity={0.45}>
      {plate ? <Plate src={plate} x={1010} y={150} w={780} h={780} duration={duration} /> : null}
      <AbsoluteFill
        style={{
          justifyContent: 'center',
          alignItems: align === 'center' ? 'center' : 'flex-start',
          padding: `0 ${align === 'center' ? 220 * u : 160 * u}px`,
          ...(plate ? {width: 900 * u} : {}),
          textAlign: align,
        }}
      >
        {m ? (
          <Rise delay={0} distance={14}>
            <div style={{display: 'flex', alignItems: 'baseline', gap: 26 * u, marginBottom: 6 * u}}>
              <div style={{fontFamily: type.label ?? type.body, fontWeight: 700, fontSize: 28 * u, letterSpacing: '0.24em',
                textTransform: 'uppercase', color: palette.muted}}>{label}</div>
              <div style={{fontFamily: type.numeric, fontWeight: 500, fontSize: 150 * u, lineHeight: 1, color: palette.text,
                letterSpacing: '-0.04em'}}>
                {pen.on ? <PenMark kind="circle" delay={14} seed={21}>{m[1].padStart(2, '0')}</PenMark> : m[1].padStart(2, '0')}
              </div>
            </div>
          </Rise>
        ) : props.kicker ? <Kicker text={props.kicker} delay={2} /> : null}
        <Rule
          width={align === 'center' ? 120 : 96}
          delay={6}
          origin={align === 'center' ? 'center' : 'left'}
          style={{margin: `${30 * u}px 0 ${38 * u}px`}}
        />
        <div
          data-carry="title"
          style={{
            fontFamily: type.heading,
            fontSize,
            lineHeight: 1.06,
            fontWeight: type.heading_weight ?? 400,
            letterSpacing: type.heading_tracking ?? '-0.015em',
            color: palette.text,
            maxWidth: (plate ? 760 : 1450) * u,
            textWrap: 'balance',
          }}
        >
          {/* the title is on the cut frame (faint) and settles by word: the end card's cut was an empty field */}
          <WordReveal text={title} delay={0} stagger={2} quick />
        </div>
        {props.subtitle ? (
          <Rise delay={22} style={{marginTop: 40 * u}}>
            <div
              style={{
                fontFamily: type.body,
                fontSize: 34 * u,
                fontWeight: 400,
                lineHeight: 1.4,
                color: palette.muted,
                maxWidth: 1100 * u,
                textWrap: 'balance',
              }}
            >
              {props.subtitle}
            </div>
          </Rise>
        ) : null}
      </AbsoluteFill>
    </Backdrop>
  );
};
