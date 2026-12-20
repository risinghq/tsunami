/**
 * The files a run can publish, as packages/tsdhn/tsdhn/engine.py OUTPUT_SPECS lists them. An
 * `object` goes to R2. A `document` is small JSON kept in the row's `documents`. A `result` is
 * the calculation or travel times the row keeps as a column.
 */
export type Storage = "object" | "document" | "result";

export interface OutputSpec {
  name: string;
  filename: string;
  contentType: string;
  required: boolean;
  storage: Storage;
}

const JSON_TYPE = "application/json";
const BINARY = "application/octet-stream";

function spec(
  name: string,
  path: string,
  contentType: string,
  required: boolean,
  storage: Storage = "object",
): OutputSpec {
  return { name, filename: path.slice(path.lastIndexOf("/") + 1), contentType, required, storage };
}

const OUTPUT_SPECS: readonly OutputSpec[] = [
  spec("input", "input.json", JSON_TYPE, true, "document"),
  spec("runtime", "runtime.json", JSON_TYPE, true, "document"),
  spec("calculation", "calculation.json", JSON_TYPE, true, "result"),
  spec("travel_times_json", "travel_times.json", JSON_TYPE, true, "result"),
  spec("travel_times_csv", "travel_times.csv", "text/csv", true),
  spec("max_height_map", "maxola.pdf", "application/pdf", false),
  spec("arrival_time_map", "ttt.pdf", "application/pdf", false),
  spec("mareogram", "mareograma.svg", "image/svg+xml", false),
  spec("max_height_grid", "forecast/zmax.u16", BINARY, false),
  spec("max_height_grid_header", "forecast/zmax.json", JSON_TYPE, false, "document"),
  spec("arrival_time_grid", "forecast/arrival.u16", BINARY, false),
  spec("arrival_time_grid_header", "forecast/arrival.json", JSON_TYPE, false, "document"),
  spec("surface_frames", "forecast/frames.i8", BINARY, false),
  spec("surface_frames_header", "forecast/frames.json", JSON_TYPE, false, "document"),
  spec("station_records", "forecast/stations.json", JSON_TYPE, false, "document"),
  spec("tides", "forecast/tides.json", JSON_TYPE, false, "document"),
  spec("flood_grid", "inundation/flood.u16", BINARY, false),
  spec("flood_grid_header", "inundation/flood.json", JSON_TYPE, false, "document"),
  spec("flood_summary", "inundation/flooding.json", JSON_TYPE, false, "document"),
];

const BY_NAME = new Map(OUTPUT_SPECS.map((output) => [output.name, output]));

export function outputSpec(name: string): OutputSpec | undefined {
  return BY_NAME.get(name);
}

export const REQUIRED_OUTPUTS = OUTPUT_SPECS.filter((output) => output.required).map(
  (output) => output.name,
);

const COMPRESSIBLE = new Set([BINARY, JSON_TYPE, "application/geo+json"]);

/**
 * "gzip" for text, JSON and grids, which shrink to a quarter or less; null for PDFs and images,
 * which are compressed already. The worker compresses before upload and R2 keeps the header, so
 * a browser unpacks the file on download.
 */
export function contentEncoding(contentType: string): "gzip" | null {
  return contentType.startsWith("text/") || COMPRESSIBLE.has(contentType) ? "gzip" : null;
}

/**
 * Where R2 keeps a run's object output, by its file name, which is unique across the specs.
 */
export function outputKey(simulationId: string, output: OutputSpec): string {
  return `simulations/${simulationId}/outputs/${output.filename}`;
}

/** Where R2 keeps a forecast's copy of an object output, which outlives the run's retention. */
export function forecastKey(event: string, name: string): string {
  return `forecasts/${event}/${name}`;
}

/** Outputs are deleted this long after a run starts, by the bucket's lifecycle rule. */
const OUTPUT_RETENTION_DAYS = 90;

export function outputsExpiredAt(startedAt: Date | null, now: Date): Date | null {
  if (!startedAt) return null;
  const expiry = new Date(startedAt.getTime() + OUTPUT_RETENTION_DAYS * 86_400_000);
  return expiry <= now ? expiry : null;
}
