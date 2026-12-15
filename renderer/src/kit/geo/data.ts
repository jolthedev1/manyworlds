// Loads the bundled geodata (renderer/public/geo, built by scripts/build_geo_assets.py) once per
// page, holding the render until it has arrived. Natural Earth + OurAirports, both public domain.
import {useEffect, useState} from 'react';
import {cancelRender, continueRender, delayRender, staticFile} from 'remotion';

export type EncRing = number[];
export type WorldData = {q: number; land: EncRing[]; lakes: EncRing[]; borders: EncRing[]; admin1: EncRing[]};
export type Region = {c: string[]; n?: string; r: EncRing[]};
export type RegionsData = {q: number; countries: Region[]; states: Region[]};
/** IATA -> [lat, lon, name, city, iso_country, 'L'|'M'] */
export type AirportsData = Record<string, [number, number, string, string, string, string]>;

export type GeoBundle = {world: WorldData; airports: AirportsData; regions: RegionsData | null};

const cache: Record<string, Promise<unknown>> = {};
const resolved: Record<string, unknown> = {};

const fetchJson = <T,>(name: string): Promise<T> => {
  if (!cache[name]) {
    cache[name] = fetch(staticFile(`geo/${name}`))
      .then((r) => {
        if (!r.ok) throw new Error(`geo/${name}: HTTP ${r.status}`);
        return r.json();
      })
      .then((j) => {
        resolved[name] = j;
        return j;
      });
  }
  return cache[name] as Promise<T>;
};

const snapshot = (needRegions: boolean): GeoBundle | null => {
  const world = resolved['world.json'] as WorldData | undefined;
  const airports = resolved['airports.json'] as AirportsData | undefined;
  const regions = (resolved['regions.json'] as RegionsData | undefined) ?? null;
  if (!world || !airports || (needRegions && !regions)) return null;
  return {world, airports, regions};
};

/** The geodata bundle, or null for the instant before it has loaded (the render waits for it). */
export const useGeoData = (needRegions: boolean): GeoBundle | null => {
  const [data, setData] = useState<GeoBundle | null>(() => snapshot(needRegions));
  const [handle] = useState(() => (snapshot(needRegions) ? null : delayRender('route_map geodata')));
  useEffect(() => {
    if (data) return;
    const names = ['world.json', 'airports.json', ...(needRegions ? ['regions.json'] : [])];
    let live = true;
    Promise.all(names.map((n) => fetchJson(n)))
      .then(() => {
        if (live) setData(snapshot(needRegions));
        if (handle !== null) continueRender(handle);
      })
      .catch((err) => cancelRender(err));
    return () => {
      live = false;
    };
  }, [data, handle, needRegions]);
  return data;
};
