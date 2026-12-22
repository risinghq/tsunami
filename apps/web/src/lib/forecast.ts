import { z } from "zod";

import { errorMessage } from "#lib/error-message.js";
import { type Grid, gridCorners, parseGrid, parseGridHeader } from "#lib/forecast-grid.js";
import { type Datum, DATUMS } from "#lib/schema/earthquake.js";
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

/** A run's grids: megabytes, needed only to colour the map. */
export interface ForecastGrids {
  height: Grid;
  arrival: Grid;
  /** The deepest water over the land of the chosen coast; null for a run that flooded none. */
  flood: Grid | null;
}

/** How far and how deep the sea came onto the coast a run flooded. */
export interface FloodSummary {
  coast: string;
  terrain: string;
  datum: Datum;
  /** Metres of the still sea above mean sea level; the figures below are measured from it. */
  sea_level: number;
  /** The simulated time, in seconds. */
  seconds: number;
  /** Square kilometres of land under water; 0 when the sea stayed out. */
  area: number;
  /** The deepest water over land, in metres. */
  deepest: number;
  /** Kilometres from the shore to the farthest water. */
  reach: number;
}

/**
 * The small forecast outputs the compute job keeps in its row, by output name. They arrive with
 * the page; only the grids are files.
 */
export interface ForecastDocuments {
  station_records?: unknown;
  tides?: unknown;
  max_height_grid_header?: unknown;
  arrival_time_grid_header?: unknown;
  surface_frames_header?: unknown;
  flood_grid_header?: unknown;
  flood_summary?: unknown;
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

const floodSchema = z.object({
  coast: z.string(),
  terrain: z.string(),
  // A flood that predates the choice ran at mean sea level and says neither.
  datum: z.enum(DATUMS).default("msl"),
  sea_level: z.number().default(0),
  seconds: z.number(),
  area: z.number(),
  deepest: z.number(),
  reach: z.number(),
}) satisfies z.ZodType<FloodSummary>;

/** What the flood left on its coast, from its job's documents; null for a run that flooded none. */
export function readFlood(documents: ForecastDocuments): FloodSummary | null {
  return documents.flood_summary === undefined ? null : floodSchema.parse(documents.flood_summary);
}

/**
 * The records and flood a run's documents hold, with the reason when they cannot be read, so the
 * rest of the page still shows. A run without station records has neither.
 */
export function readDocuments(documents: ForecastDocuments): {
  records: ForecastRecords | null;
  flood: FloodSummary | null;
  error: string | null;
} {
  if (documents.station_records === undefined) return { records: null, flood: null, error: null };
  try {
    return { records: readRecords(documents), flood: readFlood(documents), error: null };
  } catch (error) {
    return { records: null, flood: null, error: errorMessage(error) };
  }
}

/** The image corners of the flooded coast, or null when no water came ashore to frame. */
export function floodExtent(
  documents: ForecastDocuments,
  flood: FloodSummary | null,
): ReturnType<typeof gridCorners> | null {
  if (!flood || flood.area === 0) return null;
  const header = parseGridHeader(documents.flood_grid_header);
  return header ? gridCorners(header) : null;
}

type Fetch = typeof globalThis.fetch;

async function bytes(fetch: Fetch, base: string, name: string): Promise<ArrayBuffer> {
  const response = await fetch(`${base}/${name}`);
  if (!response.ok) throw new Error(`${name} answered ${response.status}`);
  return response.arrayBuffer();
}

/** Reads the height and arrival grids, and the flood's when the run has one, from `base`, the page's outputs route. */
export async function loadGrids(
  fetch: Fetch,
  base: string,
  documents: ForecastDocuments,
): Promise<ForecastGrids> {
  const flooded = documents.flood_grid_header !== undefined;
  const [height, arrival, flood] = await Promise.all([
    bytes(fetch, base, "max_height_grid"),
    bytes(fetch, base, "arrival_time_grid"),
    flooded ? bytes(fetch, base, "flood_grid") : null,
  ]);
  return {
    height: parseGrid(documents.max_height_grid_header, height),
    arrival: parseGrid(documents.arrival_time_grid_header, arrival),
    flood: flood && parseGrid(documents.flood_grid_header, flood),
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
