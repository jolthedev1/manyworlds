import React from 'react';
import {AbsoluteFill} from 'remotion';
import {BarChart} from './BarChart';
import {BigNumber} from './BigNumber';
import {BulletList} from './BulletList';
import {Comparison} from './Comparison';
import {LineChart} from './LineChart';
import {MapPins} from './MapPins';
import {Quote} from './Quote';
import {Timeline} from './Timeline';
import {TitleCard} from './TitleCard';
import {DocumentPage} from './Document';
import {Headline} from './Headline';
import {LowerThird} from './LowerThird';
import {NewsCard} from './NewsCard';
import {NumberCallout} from './NumberCallout';
import {RouteMap} from './RouteMap';
import {Ticker} from './Ticker';
import {Mechanism} from './Mechanism';
import {HeroNumber} from './stage/HeroNumber';
import {PortraitFrame} from './stage/PortraitFrame';
import {PortraitRoster} from './stage/PortraitRoster';
import {PhotoProp} from './stage/PhotoProp';
import {DocQuote} from './stage/DocQuote';
import {NameWall} from './stage/NameWall';
import {IllustrationPlate} from './stage/IllustrationPlate';
import {MoneyPipe} from './stage/MoneyPipe';
import {SpineDiagram} from './stage/SpineDiagram';
import {RunningLedger, ScaleChart, UnitGrid} from './stage/NumberMoves';
import {MacroInsert} from './MacroInsert';
import {CalendarPage} from './stage/CalendarPage';
import {CaseFile} from './stage/CaseFile';
import {useTheme} from './theme';

export {ThemeProvider, useTheme} from './theme';
export {useSync, useTransparent} from './sync';
export {StageTheme, useStage} from './theme';

// eslint-disable-next-line @typescript-eslint/no-explicit-any
type KitComponent = React.FC<{props: any; duration: number}>;

/** Registry keyed by studio.schemas.shotlist.GraphicComponent values. */
export const KIT: Record<string, KitComponent> = {
  title_card: TitleCard,
  big_number: BigNumber,
  bar_chart: BarChart,
  line_chart: LineChart,
  timeline: Timeline,
  quote: Quote,
  comparison: Comparison,
  map_pins: MapPins,
  bullet_list: BulletList,
  // v1.1 evidence kit
  headline: Headline,
  document: DocumentPage,
  news_card: NewsCard,
  ticker: Ticker,
  route_map: RouteMap,
  // v1.1 overlays (normally used in beat.graphic_overlays)
  lower_third: LowerThird,
  number_callout: NumberCallout,
  // v2.0 mechanism kit (Manim clip under the shared header)
  mechanism: Mechanism,
  // v2.5 Stage: the house scene grammar (see docs/STAGE.md)
  hero_number: HeroNumber,
  portrait_frame: PortraitFrame,
  portrait_roster: PortraitRoster,
  photo_prop: PhotoProp,
  doc_quote: DocQuote,
  name_wall: NameWall,
  illustration_plate: IllustrationPlate,
  // v2.7: one evolving diagram
  money_pipe: MoneyPipe,
  // v2.8: any episode's evolving diagram, from a declarative spec
  spine_diagram: SpineDiagram,
  // v2.9: number moves that fill the frame (a running tally, scale by area, a unit grid)
  running_ledger: RunningLedger,
  scale_chart: ScaleChart,
  unit_grid: UnitGrid,
  // v3.2 Look: macro inserts (one physical detail, very close, in the active world's materials)
  macro_insert: MacroInsert,
  // v3.3: the date a line says, as a calendar page or a week strip
  calendar: CalendarPage,
  // v3.3: the story's record as a file drawer that fills up through the film
  case_file: CaseFile,
};

/** v2.5: Stage components draw their own stage (they never sit on the paper page). */
export const STAGE_COMPONENTS = new Set([
  'hero_number', 'portrait_frame', 'portrait_roster', 'photo_prop', 'doc_quote', 'name_wall', 'illustration_plate', 'money_pipe', 'spine_diagram',
  'running_ledger', 'scale_chart', 'unit_grid', 'macro_insert', 'calendar', 'case_file',
]);

const Unknown: React.FC<{name: string}> = ({name}) => {
  const {palette, type, u} = useTheme();
  return (
    <AbsoluteFill
      style={{
        backgroundColor: palette.background,
        justifyContent: 'center',
        alignItems: 'center',
        color: palette.negative,
        fontFamily: type.body,
        fontSize: 36 * u,
      }}
    >
      Unknown graphic component: {name}
    </AbsoluteFill>
  );
};

export const KitGraphic: React.FC<{
  component: string;
  props?: Record<string, unknown>;
  duration: number;
}> = ({component, props, duration}) => {
  const C = KIT[component];
  if (!C) return <Unknown name={component} />;
  return <C props={props ?? {}} duration={duration} />;
};
