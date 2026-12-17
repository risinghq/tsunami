import catalogue from "../../../../packages/tsdhn/tsdhn/data/stations.json";

import type { MapPoint } from "#lib/map-stage.svelte.js";

/** A port the model reports an arrival for, with a tide gauge in the same place. */
export interface Station {
  name: string;
  lat: number;
  lon: number;
}

/** Every port the estimate and the forecast cover, north to south; the model package owns the list. */
export const STATIONS: readonly Station[] = catalogue.map(({ name, lat, lon }) => ({
  name,
  lat,
  lon,
}));

/** What a run's map marks: every station, then the points the user added, drawn apart. */
export function mapPoints(own: readonly Station[] = []): MapPoint[] {
  return [...STATIONS, ...own.map(({ name, lat, lon }) => ({ name, lat, lon, own: true }))];
}
