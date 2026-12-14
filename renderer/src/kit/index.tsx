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
import {useTheme} from './theme';

export {ThemeProvider, useTheme} from './theme';
export {useSync, useTransparent} from './sync';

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
};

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
