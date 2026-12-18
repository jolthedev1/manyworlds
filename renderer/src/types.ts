// Mirror of studio/schemas/render_plan.py (pydantic, snake_case keys).

export type Palette = {
  background: string;
  surface: string;
  text: string;
  muted: string;
  accent: string;
  accent_2: string;
  negative: string;
};

export type Typography = {
  heading: string;
  body: string;
  numeric: string;
  heading_weight?: number; // v1.9: 400 = the kit's serif look; heavy grotesk brands use 700-800
  heading_tracking?: string; // v1.9: letter-spacing for titles, e.g. '-0.02em'
  label?: string | null; // v2.1: kickers, labels, source lines (default: body)
};

export type RenderCamera = {
  move: string; // static | push_in | pull_out | pan_left | pan_right | parallax
  start_scale: number;
  end_scale: number;
  ease: string; // linear | easeIn | easeOut | easeInOut
  delay_frames?: number; // v1.7: hold before the move starts
  focus_x?: number; // v1.7: push/pull origin 0..1 (the subject)
  focus_y?: number;
};

export type RenderOverlay = {
  kind: string; // date_stamp | lower_third | location | source_credit | stat
  text: string;
  subtext?: string | null;
};

export type GraphicSpec = {
  component: string;
  props?: Record<string, unknown>;
  provenance?: string | null; // v1.2: sourced | unsourced | illustrative | recreated
};

export type RenderBeat = {
  id: string;
  start_frame: number;
  duration_frames: number;
  kind: 'image' | 'video' | 'graphic';
  src?: string | null;
  camera?: Partial<RenderCamera> | null;
  graphic?: GraphicSpec | null;
  overlay?: RenderOverlay | null;
  transition_in?: string; // hard_cut | crossfade | dip_to_black | whip | v2.6: push | slide | iris
  credit?: string | null;
  // v1.1
  backdrop?: RenderBackdrop | null;
  graphic_overlays?: RenderGraphicOverlay[] | null;
  sync?: RenderSync[] | null;
  reveal_frame?: number; // v1.7: beat-local frame the overlay lands
  transition_frames?: number | null; // v2.6: length of transition_in (null = house default)
  carry?: RenderCarry | null; // v2.6: a shared element carried in from the previous scene
  callback?: boolean; // 1.3: a deliberate callback (the shot planner); render-neutral
  world?: RenderWorld | null; // v3 Look: the world the beat is set in (docs/LOOK.md); absent = the Stage as before
};

/** v3 Look: the world a beat is set in (renderer/src/kit/worlds). */
export type RenderWorld = {
  name: 'vault' | 'desk' | 'archive' | 'map' | 'street' | 'spotlight';
  temp?: number; // the act's temperature, -1 cool .. +1 hot
  field?: 'cobalt' | 'bottle' | 'amber' | 'oxblood' | 'bone' | null; // Spotlight colour field
  photo?: string | null; // Street: the picture under the type (graphic beats)
  kicker?: string | null;
  title?: string | null;
  set_piece?: boolean;
  props?: string[] | null;
  seed?: string | null;
  compose?: string | null; // v3.1: the world-native composition (kit/worlds/compositions.tsx WORLD_KIT)
};

/** v2.6: the previous scene's `source` slot flies and morphs into this scene's `target` slot. */
export type RenderCarry = {
  source: string;
  target: string;
  reveal?: 'auto' | 'expand' | 'cut';
  frames?: number | null;
};

/** v2.6: consecutive Stage scenes shot as one continuous camera move across one set. */
export type RenderSequence = {
  id: string;
  beats: string[];
  direction?: 'right' | 'left' | 'down' | 'up';
  drift?: number; // px/s at 1080p
  pan_frames?: number;
};

/** v2.6 house motion: present = micro-motion on the Stage (absent = the v2.5 look). */
export type RenderMotion = {
  micro?: boolean;
  carry_frames?: number;
};

/** v1.1: media a graphic beat is composited over. */
export type RenderBackdrop = {
  kind: 'image' | 'video';
  src: string;
  dim?: number; // 0..0.95, default 0.55
  blur?: number; // px at 1080p, 0..24, default 0
  camera?: Partial<RenderCamera> | null;
};

/** v1.1: a word-anchored animation moment, in frames from the beat start. */
export type SyncEvent = 'land' | 'highlight' | 'reveal' | 'hit';
export type RenderSync = {
  frame: number;
  event: SyncEvent;
  target?: string | null;
};

/** v1.1: lower_third / number_callout (or any kit component) over a beat; frames from beat start. */
export type RenderGraphicOverlay = {
  component: string;
  props?: Record<string, unknown>;
  provenance?: string | null; // v1.2: illustrative | recreated get an on-screen label
  start_frame?: number;
  duration_frames?: number | null; // null = to the beat end
};

export type RenderCaptionWord = {
  text: string;
  start_frame: number;
  end_frame: number;
};

export type RenderCaption = {
  start_frame: number;
  end_frame: number;
  text: string;
  words?: RenderCaptionWord[] | null; // v1.1
};

/** v1.2: styled type for an editor-chosen moment (key number, reveal), timed to the words. */
export type RenderEmphasisWord = {
  text: string;
  start_frame: number;
  end_frame: number;
  key?: boolean;
};

export type RenderEmphasis = {
  start_frame: number;
  end_frame: number;
  kind: 'number' | 'reveal' | 'phrase';
  words: RenderEmphasisWord[];
  position?: 'lower_left' | 'lower_center' | 'center' | 'upper_left';
};

/** v1.1: the finishing layer over the whole frame. */
export type RenderTexture = {
  grain?: number; // 0..0.3, default 0.06
  vignette?: number; // 0..1, default 0.35
  drift?: boolean; // default true
  motion_blur?: boolean; // default true
};

export type RenderAudio = {
  src: string;
  start_frame?: number;
  volume?: number;
};

/** v1.2: the property's graphics treatment (from its style card). */
export type RenderGraphics = {
  line_weight?: number; // px at 1080p; 3 = kit default
  corner_radius?: number; // px at 1080p; 6 = kit default
  motion?: string;
  label_provenance?: boolean;
};

/** v1.9: the channel identity kit. */
export type RenderBrand = {
  name: string;
  tagline?: string;
  card?: 'paper' | 'dark';
  paper?: {paper?: string; surface?: string; ink?: string; muted?: string; rule?: string; margin?: string};
  pen?: string;
  pen_marks?: boolean;
  hand_font?: string;
  note_style?: 'hand' | 'italic';
  page?: 'ruled' | 'rag';
  bug?: boolean;
  bug_corner?: 'top_left' | 'top_right';
  chapter_label?: string;
};

/** v2.5: one chapter of the Stage's chapter tag (frames are plan frames). */
export type RenderStageChapter = {start_frame: number; label: string; number?: number | string | null};

/** v2.5 Stage: the house scene grammar (dark textured stage, one accent, three type roles). */
export type RenderStage = {
  base?: string; // ink-navy stage colour
  accent?: string; // the one accent (hero-number field, highlights, chapter number)
  secondary?: string; // paper cream: type, frames, pills
  muted?: string;
  texture?: 'ledger' | 'plain';
  grain?: number; // 0..0.3, the stage's own grain when the plan has no global texture
  drift?: boolean; // slow parallax drift of the backdrop layers
  bug?: string | null; // channel bug text, bottom-right ("" / null = brand name, false-y + no brand = none)
  show_bug?: boolean;
  chapters?: RenderStageChapter[];
  chapter_tag?: 'stage' | 'always' | 'off';
  charts?: boolean; // full-screen kit graphics (charts, cards) sit on the stage too
};

export type RenderPlan = {
  schema_version?: '1.0' | '1.1' | '1.2' | '1.3';
  video_id: string;
  fps: number;
  width: number;
  height: number;
  duration_frames: number;
  palette: Palette;
  typography: Typography;
  beats: RenderBeat[];
  captions?: RenderCaption[];
  burn_in_captions?: boolean;
  caption_style?: 'clean' | 'word_highlight'; // v1.1
  caption_preset?: string; // v1.2: documentary | editorial | playful | clean | kinetic
  emphasis?: RenderEmphasis[] | null; // v1.2
  graphics?: RenderGraphics | null; // v1.2
  texture?: RenderTexture | null; // v1.1; absent = no global finishing layer (1.0 look)
  brand?: RenderBrand | null; // v1.9
  stage?: RenderStage | null; // v2.5
  audio?: RenderAudio[];
  sequences?: RenderSequence[]; // v2.6
  motion?: RenderMotion | null; // v2.6
};

export const DEFAULT_PALETTE: Palette = {
  background: '#0E0F12',
  surface: '#1A1C22',
  text: '#F3F1EA',
  muted: '#9A9890',
  accent: '#E8B44A',
  accent_2: '#4FA3A5',
  negative: '#D9614C',
};

export const DEFAULT_TYPOGRAPHY: Typography = {
  heading: "Georgia, 'Times New Roman', serif",
  body: "'Helvetica Neue', Arial, sans-serif",
  numeric: "'Helvetica Neue', Arial, sans-serif",
};
