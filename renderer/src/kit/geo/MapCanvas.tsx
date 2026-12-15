// Draws the static map layers (sea, land, coast, borders, water lining) to a <canvas> each frame.
// Same Skia rasteriser as SVG, but without the SVG paint pipeline: Path2D objects are parsed once
// and re-stroked under a new transform, which is several times faster for 30k-point coastlines.
import React, {useLayoutEffect, useRef} from 'react';

export type MapLayer = {
  d: string;
  fill?: string;
  fillRule?: CanvasFillRule;
  stroke?: string;
  /** Stroke width in screen pixels (constant under zoom). */
  width?: number;
  /** Dash pattern in screen pixels. */
  dash?: number[];
  /** Clip to the map outline (wrapping projections). */
  clip?: boolean;
};

const cache = new Map<string, Path2D>();
const path2d = (d: string): Path2D => {
  let p = cache.get(d);
  if (!p) {
    p = new Path2D(d);
    cache.set(d, p);
    if (cache.size > 48) cache.delete(cache.keys().next().value as string);
  }
  return p;
};

export const MapCanvas: React.FC<{
  width: number;
  height: number;
  k: number;
  ox: number;
  oy: number;
  outline: string | null;
  layers: MapLayer[];
  opacity: number;
}> = ({width, height, k, ox, oy, outline, layers, opacity}) => {
  const ref = useRef<HTMLCanvasElement>(null);
  useLayoutEffect(() => {
    const c = ref.current;
    const ctx = c?.getContext('2d');
    if (!c || !ctx) return;
    ctx.setTransform(1, 0, 0, 1, 0, 0);
    ctx.clearRect(0, 0, c.width, c.height);
    ctx.setTransform(k, 0, 0, k, ox, oy);
    ctx.lineJoin = 'round';
    ctx.lineCap = 'round';
    const clipPath = outline ? path2d(outline) : null;
    let clipped = false;
    for (const L of layers) {
      if (!L.d) continue;
      const want = Boolean(L.clip && clipPath);
      if (want !== clipped) {
        if (clipped) ctx.restore();
        else {
          ctx.save();
          ctx.clip(clipPath!);
        }
        clipped = want;
      }
      const p = path2d(L.d);
      if (L.fill) {
        ctx.fillStyle = L.fill;
        ctx.fill(p, L.fillRule ?? 'nonzero');
      }
      if (L.stroke && L.width) {
        ctx.strokeStyle = L.stroke;
        ctx.lineWidth = L.width / k;
        ctx.setLineDash(L.dash ? L.dash.map((v) => v / k) : []);
        ctx.stroke(p);
      }
    }
    if (clipped) ctx.restore();
  });
  return <canvas ref={ref} width={width} height={height} style={{position: 'absolute', inset: 0, width: '100%', height: '100%', opacity}} />;
};
