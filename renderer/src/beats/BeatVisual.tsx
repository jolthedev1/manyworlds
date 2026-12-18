import React from 'react';
import {AbsoluteFill, Img, OffthreadVideo} from 'remotion';
import {KitGraphic} from '../kit';
import {ProvenanceTag} from '../kit/Provenance';
import {alpha, luminance, resolveSrc} from '../kit/common';
import {BeatContextProvider, useSync} from '../kit/sync';
import {PaperTheme, StageTheme, useTheme} from '../kit/theme';
import {RenderBackdrop, RenderBeat} from '../types';
import {CameraMove, StillDrift} from './Camera';
import {WorldFrame, WorldMedia, worldProps} from '../kit/worlds';

const cover: React.CSSProperties = {width: '100%', height: '100%', objectFit: 'cover'};

const Missing: React.FC<{what: string}> = ({what}) => {
  const {palette, type, u} = useTheme();
  return (
    <AbsoluteFill
      style={{
        backgroundColor: palette.surface,
        justifyContent: 'center',
        alignItems: 'center',
        color: palette.muted,
        fontFamily: type.body,
        fontSize: 30 * u,
      }}
    >
      {what}
    </AbsoluteFill>
  );
};

/** v1.1: media under a graphic beat, with its own camera, darkened by `dim`, blurred by `blur`. */
const BackdropMedia: React.FC<{backdrop: RenderBackdrop; seed: string; duration: number}> = ({backdrop, seed, duration}) => {
  const {u, width, height, texture, palette} = useTheme();
  // v1.2: wash toward the style's ground: black for dark styles, paper for light ones (stronger, so ink reads)
  const light = luminance(palette.background) > 0.5;
  const dim = Math.max(light ? 0.74 : 0, Math.min(0.95, Number(backdrop.dim ?? 0.55)));
  const blur = Math.max(0, Math.min(24, Number(backdrop.blur ?? 0))) * u;
  // Blur softens the frame edges toward transparent; overscale slightly to hide that.
  const overscale = blur > 0 ? 1 + (blur * 3) / (Math.min(width, height) / 2) : 1;
  const media =
    backdrop.kind === 'video' ? (
      <OffthreadVideo src={resolveSrc(backdrop.src)} muted style={cover} />
    ) : (
      <StillDrift seed={seed} duration={duration} enabled={Boolean(texture?.drift)}>
        <Img src={resolveSrc(backdrop.src)} style={cover} />
      </StillDrift>
    );
  return (
    <AbsoluteFill style={{backgroundColor: '#000', overflow: 'hidden'}}>
      <AbsoluteFill style={{filter: blur > 0 ? `blur(${blur.toFixed(2)}px)` : undefined, transform: `scale(${overscale})`}}>
        <CameraMove camera={backdrop.camera} duration={duration}>
          {media}
        </CameraMove>
      </AbsoluteFill>
      <AbsoluteFill style={{backgroundColor: light ? alpha(palette.background, dim) : `rgba(0,0,0,${dim})`}} />
    </AbsoluteFill>
  );
};

/** v1.1 `hit`: a brief punch-in and accent flash on the whole beat picture. */
const HitPunch: React.FC<{children: React.ReactNode}> = ({children}) => {
  const sync = useSync();
  const {palette} = useTheme();
  const h = sync.hit();
  if (h <= 0) return <>{children}</>;
  return (
    <AbsoluteFill>
      <AbsoluteFill style={{transform: `scale(${1 + 0.014 * h})`}}>{children}</AbsoluteFill>
      <AbsoluteFill
        style={{
          pointerEvents: 'none',
          mixBlendMode: 'screen',
          background: `radial-gradient(ellipse 75% 70% at 50% 50%, ${alpha(palette.accent, 0)} 40%, ${alpha(palette.accent, 0.22 * h)} 100%)`,
        }}
      />
      <AbsoluteFill style={{pointerEvents: 'none', backgroundColor: `rgba(255,255,255,${0.06 * h})`}} />
    </AbsoluteFill>
  );
};

/** v2.5: the Stage wins over the paper page when the plan has one. */
const StageOrPaper: React.FC<{children: React.ReactNode}> = ({children}) => {
  const {stage} = useTheme();
  return stage && stage.charts ? <StageTheme>{children}</StageTheme> : <PaperTheme>{children}</PaperTheme>;
};

/** v2.6: a designed camera on a full-screen graphic (the shot planner's push toward a card's landing). Only a
 * push or a pull is applied, so plans whose graphics carry `static` or ambient cameras render exactly as before. */
const GraphicCamera: React.FC<{beat: RenderBeat; children: React.ReactNode}> = ({beat, children}) => {
  const move = beat.camera?.move;
  if (move !== 'push_in' && move !== 'pull_out') return <>{children}</>;
  return (
    <CameraMove camera={beat.camera} duration={beat.duration_frames}>
      {children}
    </CameraMove>
  );
};

/** The picture of a beat (no overlays): image, video or kit graphic (optionally over a backdrop). */
export const BeatVisual: React.FC<{beat: RenderBeat}> = ({beat}) => {
  const {texture} = useTheme();
  const duration = beat.duration_frames;
  const backdrop = beat.kind === 'graphic' && beat.backdrop?.src ? beat.backdrop : null;
  let body: React.ReactNode;
  if (beat.kind === 'graphic') {
    body = !beat.graphic?.component ? (
      <Missing what={`beat ${beat.id}: graphic missing`} />
    ) : (
      <AbsoluteFill>
        {backdrop ? <BackdropMedia backdrop={backdrop} seed={beat.id} duration={duration} /> : null}
        {backdrop ? (
          <KitGraphic component={beat.graphic.component} props={beat.graphic.props} duration={duration} />
        ) : (
          // v1.9: a full-screen graphic sits on the brand's page (a no-op without a paper brand);
          // v2.5: with a plan stage it sits on the Stage instead (a no-op without one)
          <GraphicCamera beat={beat}>
            <StageOrPaper>
              {beat.world ? (
                // v3 Look: the beat's world draws the ground and re-points the palette; the component draws as usual
                <WorldFrame spec={beat.world} duration={duration} component={beat.graphic.component} props={beat.graphic.props}>
                  <KitGraphic component={beat.graphic.component} props={worldProps(beat.world, beat.graphic.component, beat.graphic.props ?? {})} duration={duration} />
                </WorldFrame>
              ) : (
                <KitGraphic component={beat.graphic.component} props={beat.graphic.props} duration={duration} />
              )}
            </StageOrPaper>
          </GraphicCamera>
        )}
        <ProvenanceTag provenance={beat.graphic.provenance} />
      </AbsoluteFill>
    );
  } else if (!beat.src) {
    body = <Missing what={`beat ${beat.id}: src missing`} />;
  } else if (beat.kind === 'video') {
    body = (
      <CameraMove camera={beat.camera} duration={duration}>
        <OffthreadVideo src={resolveSrc(beat.src)} muted style={cover} />
      </CameraMove>
    );
  } else {
    body = (
      <CameraMove camera={beat.camera} duration={duration}>
        <StillDrift seed={beat.id} duration={duration} enabled={Boolean(texture?.drift)}>
          <Img src={resolveSrc(beat.src)} style={cover} />
        </StillDrift>
      </CameraMove>
    );
  }
  // v3 Look: real pictures in the Street world take the house grade and the house type
  if (beat.kind !== 'graphic' && beat.world?.name === 'street') body = <WorldMedia spec={beat.world} duration={duration}>{body}</WorldMedia>;
  return (
    <BeatContextProvider sync={beat.sync} transparent={Boolean(backdrop)}>
      <HitPunch>{body}</HitPunch>
    </BeatContextProvider>
  );
};
