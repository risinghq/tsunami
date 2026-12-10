import { type Grid, parseGrid } from "#lib/forecast-grid.js";
import { parseStationRecords, type StationRecords } from "#lib/station-records.js";
import { parseTides, type Tides } from "#lib/tides.js";

/** A forecast's station outputs: a few kilobytes, enough for the summary and the tide gauges. */
export interface ForecastRecords {
  stations: StationRecords;
  /** Null for a job that predates the tide output. */
  tides: Tides | null;
}

/** A forecast's two grids: megabytes, needed only to colour the map. */
export interface ForecastGrids {
  height: Grid;
  arrival: Grid;
}

export type Forecast = ForecastRecords & ForecastGrids;

/** Whether a job's outputs are those of the forecast model. */
export function isForecast(outputs: string[]): boolean {
  return outputs.includes("max_height_grid");
}

type Fetch = typeof globalThis.fetch;

async function file(fetch: Fetch, base: string, name: string): Promise<Response> {
  const response = await fetch(`${base}/${name}`);
  if (!response.ok) throw new Error(`${name} answered ${response.status}`);
  return response;
}

/** Reads the station records and tides from `base`, the page's outputs route. */
export async function loadRecords(
  fetch: Fetch,
  base: string,
  withTides: boolean,
): Promise<ForecastRecords> {
  const [stationDocument, tideDocument] = await Promise.all([
    file(fetch, base, "station_records").then((r) => r.json()),
    withTides ? file(fetch, base, "tides").then((r) => r.json()) : null,
  ]);
  const stations = parseStationRecords(stationDocument);
  return {
    stations,
    tides: tideDocument === null ? null : parseTides(tideDocument, stations.time.length),
  };
}

/** Reads the height and arrival grids from `base`, the page's outputs route. */
export async function loadGrids(fetch: Fetch, base: string): Promise<ForecastGrids> {
  const [heightHeader, height, arrivalHeader, arrival] = await Promise.all([
    file(fetch, base, "max_height_grid_header").then((r) => r.json()),
    file(fetch, base, "max_height_grid").then((r) => r.arrayBuffer()),
    file(fetch, base, "arrival_time_grid_header").then((r) => r.json()),
    file(fetch, base, "arrival_time_grid").then((r) => r.arrayBuffer()),
  ]);
  return { height: parseGrid(heightHeader, height), arrival: parseGrid(arrivalHeader, arrival) };
}
