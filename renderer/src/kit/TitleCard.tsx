import React from 'react';
import {AbsoluteFill} from 'remotion';
import {Backdrop, Kicker, Rise, Rule, WordReveal, str} from './common';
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
  const {palette, type, u} = useTheme();
  const title = str(props.title, 'Untitled');
  const align = props.align === 'left' ? 'left' : 'center';
  const long = title.length > 38;
  const fontSize = (long ? 92 : 124) * u;

  return (
    <Backdrop image={props.background_src} duration={duration} imageOpacity={0.45}>
      <AbsoluteFill
        style={{
          justifyContent: 'center',
          alignItems: align === 'center' ? 'center' : 'flex-start',
          padding: `0 ${align === 'center' ? 220 * u : 160 * u}px`,
          textAlign: align,
        }}
      >
        {props.kicker ? <Kicker text={props.kicker} delay={2} /> : null}
        <Rule
          width={align === 'center' ? 120 : 96}
          delay={6}
          origin={align === 'center' ? 'center' : 'left'}
          style={{margin: `${30 * u}px 0 ${38 * u}px`}}
        />
        <div
          style={{
            fontFamily: type.heading,
            fontSize,
            lineHeight: 1.06,
            fontWeight: 400,
            letterSpacing: '-0.015em',
            color: palette.text,
            maxWidth: 1450 * u,
            textWrap: 'balance',
          }}
        >
          <WordReveal text={title} delay={8} stagger={3} />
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
