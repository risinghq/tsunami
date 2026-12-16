import catalogue from "../../../../packages/tsdhn/tsdhn/data/stations.json";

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
