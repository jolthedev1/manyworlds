import React from 'react';
import {AbsoluteFill, Audio, Sequence, useCurrentFrame} from 'remotion';
import {Beat} from './beats/Beat';
import {Captions, WordCaptions} from './beats/Captions';
import {EmphasisCaptions} from './beats/Emphasis';
import {BeatOverlay, CreditLine} from './beats/Overlay';
import {KitGraphic} from './kit';
import {ProvenanceTag} from './kit/Provenance';
import {FastGrain, resolveSrc} from './kit/common';
import {BeatContextProvider} from './kit/sync';
import {ChannelBug} from './kit/Brand';
import {StageChrome} from './kit/stage/Chrome';
import {resolveStage} from './kit/stage/tokens';
import {LayoutProbe} from './qc/LayoutProbe';
import {loadVendoredFonts} from './kit/fonts';
import {MotionProvider, BeatStartProvider} from './motion/context';
import {CaptionTrackProvider} from './beats/captionTrack';

loadVendoredFonts();
import {ResolvedTexture, ThemeProvider} from './kit/theme';
import {RenderBeat, RenderPlan} from './types';

/**
 * v1.1 finishing layer. A plan with `texture` (or schema_version "1.1", which implies the
 * defaults) gets it; a 1.0 plan without it renders exactly as before.
 */
export const resolveTexture = (plan: RenderPlan): ResolvedTexture | null => {
  if (!plan.texture && (plan.schema_version ?? '1.0') === '1.0') return null;
  const t = plan.texture ?? {};
  const clamp = (v: unknown, lo: number, hi: number, d: number) => {
    const n = Number(v);
    return Number.isFinite(n) ? Math.max(lo, Math.min(hi, n)) : d;
  };
  return {
    grain: clamp(t.grain, 0, 0.3, 0.06),
    vignette: clamp(t.vignette, 0, 1, 0.35),
    drift: t.drift ?? true,
    motion_blur: t.motion_blur ?? true,
  };
};

/** v1.9: true while a full-screen graphic sits on the brand's paper page. */
export const onPaperAt = (plan: RenderPlan, beats: RenderBeat[], frame: number): boolean => {
  if (plan.brand?.card !== 'paper') return false;
  const b = beats.find((x) => frame >= x.start_frame && frame < x.start_frame + x.duration_frames);
  return Boolean(b && b.kind === 'graphic' && !b.backdrop?.src);
};

/** The global vignette, kept off the paper page (a dark falloff makes paper look dirty). */
const PictureVignette: React.FC<{strength: number; plan: RenderPlan; beats: RenderBeat[]}> = ({strength, plan, beats}) => {
  const frame = useCurrentFrame();
  return <VignetteLayer strength={onPaperAt(plan, beats, frame) ? 0 : strength} />;
};

const VignetteLayer: React.FC<{strength: number}> = ({strength}) =>
  strength > 0 ? (
    <AbsoluteFill
      style={{
        pointerEvents: 'none',
        background: `radial-gradient(ellipse 78% 74% at 50% 48%, rgba(0,0,0,0) 50%, rgba(0,0,0,${(strength * 0.85).toFixed(3)}) 88%, rgba(0,0,0,${Math.min(1, strength * 1.25).toFixed(3)}) 100%)`,
      }}
    />
  ) : null;

export const Video: React.FC<RenderPlan> = (plan) => {
  const beats = [...(plan.beats ?? [])].sort((a, b) => a.start_frame - b.start_frame);
  const texture = resolveTexture(plan);
  const showCaptions = Boolean(plan.burn_in_captions && plan.captions?.length);
  const stage = resolveStage(plan.stage, plan.brand);
  return (
    <ThemeProvider
      palette={plan.palette}
      typography={plan.typography}
      captionSafe={showCaptions}
      texture={texture}
      graphics={plan.graphics}
      brand={plan.brand ?? null}
      stage={stage}
    >
      <MotionProvider plan={plan} beats={beats}>
      <CaptionTrackProvider captions={showCaptions ? plan.captions ?? [] : []}>
      <AbsoluteFill style={{backgroundColor: '#000'}}>
        {/* Pictures */}
        {beats.map((beat, i) => (
          <Sequence
            key={beat.id}
            name={`${beat.id} · ${beat.kind}${beat.graphic?.component ? ` · ${beat.graphic.component}` : ''}${beat.backdrop ? ' · over backdrop' : ''}`}
            from={beat.start_frame}
            durationInFrames={beat.duration_frames}
          >
            <BeatStartProvider start={beat.start_frame}>
              <Beat beat={beat} prev={beats[i - 1]} next={beats[i + 1]} />
            </BeatStartProvider>
          </Sequence>
        ))}

        {/* v1.1 texture: vignette sits on the picture, under every text layer */}
        {texture ? <PictureVignette strength={texture.vignette} plan={plan} beats={beats} /> : null}

        {/* Overlays and credits, above every picture */}
        {beats.map((beat) =>
          beat.overlay || beat.credit ? (
            <Sequence
              key={`ov-${beat.id}`}
              name={`${beat.id} · overlay`}
              from={beat.start_frame}
              durationInFrames={beat.duration_frames}
            >
              {beat.overlay ? (
                <Sequence
                  from={Math.min(beat.reveal_frame ?? 0, beat.duration_frames - 1)}
                  durationInFrames={beat.duration_frames - Math.min(beat.reveal_frame ?? 0, beat.duration_frames - 1)}
                >
                  <BeatOverlay
                    overlay={beat.overlay}
                    duration={beat.duration_frames - Math.min(beat.reveal_frame ?? 0, beat.duration_frames - 1)}
                  />
                </Sequence>
              ) : null}
              {beat.credit ? <div data-qc="chrome"><CreditLine text={beat.credit} duration={beat.duration_frames} /></div> : null}
            </Sequence>
          ) : null,
        )}

        {/* v1.1 graphic overlays (lower_third, number_callout, ...) over the beat */}
        {beats.flatMap((beat) =>
          (beat.graphic_overlays ?? []).map((go, k) => {
            const start = Math.max(0, Math.round(Number(go.start_frame ?? 0)));
            const dur = Math.min(
              beat.duration_frames - start,
              go.duration_frames ? Math.round(Number(go.duration_frames)) : beat.duration_frames - start,
            );
            if (!go?.component || dur <= 0) return null;
            return (
              <Sequence
                key={`go-${beat.id}-${k}`}
                name={`${beat.id} · ${go.component}`}
                from={beat.start_frame + start}
                durationInFrames={dur}
              >
                <BeatContextProvider sync={beat.sync} offset={start} transparent>
                  <KitGraphic component={go.component} props={go.props} duration={dur} />
                  <ProvenanceTag provenance={go.provenance} />
                </BeatContextProvider>
              </Sequence>
            );
          }),
        )}

        {/* v1.1 texture: animated grain over the whole picture, under the captions */}
        {texture && texture.grain > 0 ? <FastGrain opacity={texture.grain} /> : null}

        {/* v1.9 channel mark, under captions, over the picture (v2.5: the Stage brings its own chrome) */}
        {stage ? <StageChrome beats={beats} /> : plan.brand?.bug !== false && plan.brand ? <ChannelBug beats={beats} /> : null}

        {/* v1.2 editorial emphasis: styled type for a key number or reveal, never over full subtitles */}
        {!showCaptions && plan.emphasis?.length ? (
          <EmphasisCaptions events={plan.emphasis} preset={plan.caption_preset ?? 'documentary'} />
        ) : null}

        {showCaptions ? (
          plan.caption_style === 'word_highlight' ? (
            <WordCaptions captions={plan.captions ?? []} />
          ) : (
            <Captions captions={plan.captions ?? []} />
          )
        ) : null}

        {/* QC: the layout probe (renderer/layout.mjs renders with qc_layout: true) */}
        {(plan as RenderPlan & {qc_layout?: boolean}).qc_layout ? <LayoutProbe /> : null}

        {(plan.audio ?? []).map((a, i) => (
          <Sequence key={`au-${i}`} name={`audio ${a.src}`} from={a.start_frame ?? 0} layout="none">
            <Audio src={resolveSrc(a.src)} volume={a.volume ?? 1} />
          </Sequence>
        ))}
      </AbsoluteFill>
      </CaptionTrackProvider>
      </MotionProvider>
    </ThemeProvider>
  );
};
