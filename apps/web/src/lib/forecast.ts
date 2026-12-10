import { type Grid, gridCorners, parseGrid, parseGridHeader } from "#lib/forecast-grid.js";
import {
  type Frames,
  type FramesHeader,
  parseFrames,
  parseFramesHeader,
} from "#lib/surface-frames.js";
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

/**
 * The small forecast outputs the compute job keeps in its row, by output name. They arrive with
 * the page; only the two grids are files.
 */
export interface ForecastDocuments {
  station_records?: unknown;
  tides?: unknown;
  max_height_grid_header?: unknown;
  arrival_time_grid_header?: unknown;
  surface_frames_header?: unknown;
}

/** Whether a job's outputs are those of the forecast model. */
export function isForecast(outputs: string[]): boolean {
  return outputs.includes("max_height_grid");
}

/** The station records and tides of a forecast, from its job's documents. */
export function readRecords(documents: ForecastDocuments): ForecastRecords {
  if (documents.station_records === undefined) throw new Error("station_records is missing");
  const stations = parseStationRecords(documents.station_records);
  return {
    stations,
    tides: documents.tides === undefined ? null : parseTides(documents.tides, stations.time.length),
  };
}

/**
 * The image corners of the forecast's grids, from the height header in its documents, so a map
 * frames the forecast area before the grids arrive. Both grids share one extent.
 */
export function gridExtent(documents: ForecastDocuments): ReturnType<typeof gridCorners> | null {
  const header = parseGridHeader(documents.max_height_grid_header);
  return header ? gridCorners(header) : null;
}

type Fetch = typeof globalThis.fetch;

async function bytes(fetch: Fetch, base: string, name: string): Promise<ArrayBuffer> {
  const response = await fetch(`${base}/${name}`);
  if (!response.ok) throw new Error(`${name} answered ${response.status}`);
  return response.arrayBuffer();
}

/** Reads the height and arrival grids from `base`, the page's outputs route. */
export async function loadGrids(
  fetch: Fetch,
  base: string,
  documents: ForecastDocuments,
): Promise<ForecastGrids> {
  const [height, arrival] = await Promise.all([
    bytes(fetch, base, "max_height_grid"),
    bytes(fetch, base, "arrival_time_grid"),
  ]);
  return {
    height: parseGrid(documents.max_height_grid_header, height),
    arrival: parseGrid(documents.arrival_time_grid_header, arrival),
  };
}

/** The run's sea-surface frames header, from its documents; null for a run that kept none. */
export function framesHeader(documents: ForecastDocuments): FramesHeader | null {
  return parseFramesHeader(documents.surface_frames_header);
}

/** Reads the frames from `base`, the page's outputs route. Megabytes, so only on request. */
export async function loadFrames(
  fetch: Fetch,
  base: string,
  header: FramesHeader,
): Promise<Frames> {
  return parseFrames(header, await bytes(fetch, base, "surface_frames"));
}
