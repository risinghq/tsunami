import { type Grid, parseGrid } from "#lib/forecast-grid.js";
import { parseStationRecords, type StationRecords } from "#lib/station-records.js";
import { parseTides, type Tides } from "#lib/tides.js";

/** The outputs of a forecast job, read into what the result page draws. */
export interface Forecast {
  height: Grid;
  arrival: Grid;
  stations: StationRecords;
  /** Null for a job that predates the tide output. */
  tides: Tides | null;
}

/** Whether a job's outputs are those of the forecast model. */
export function isForecast(outputs: string[]): boolean {
  return outputs.includes("max_height_grid");
}

/** Reads the forecast outputs from `base`, the page's `/outputs` route. */
export async function loadForecast(
  fetch: typeof globalThis.fetch,
  base: string,
  withTides: boolean,
): Promise<Forecast> {
  async function file(name: string): Promise<Response> {
    const response = await fetch(`${base}/${name}`);
    if (!response.ok) throw new Error(`${name} answered ${response.status}`);
    return response;
  }
  const json = async (name: string): Promise<unknown> => (await file(name)).json();
  const bytes = async (name: string) => (await file(name)).arrayBuffer();

  const [heightHeader, height, arrivalHeader, arrival, stationDocument, tideDocument] =
    await Promise.all([
      json("max_height_grid_header"),
      bytes("max_height_grid"),
      json("arrival_time_grid_header"),
      bytes("arrival_time_grid"),
      json("station_records"),
      withTides ? json("tides") : null,
    ]);
  const stations = parseStationRecords(stationDocument);
  return {
    height: parseGrid(heightHeader, height),
    arrival: parseGrid(arrivalHeader, arrival),
    stations,
    tides: tideDocument === null ? null : parseTides(tideDocument, stations.time.length),
  };
}
