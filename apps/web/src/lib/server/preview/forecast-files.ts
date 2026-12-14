import type { EarthquakeInput } from "#lib/schema/earthquake.js";

import type { CannedFile } from "./canned.js";
import { haversineKm, PORTS, WAVE_KM_PER_HOUR } from "./ports.js";

/**
 * Stand-in forecast files for the preview, in the worker's formats. The wave
 * spreads from the epicentre at one speed and loses height as 1/√r; the coast
 * is the line through the ports. It shows the page, not a forecast.
 */

const HALF_SPAN_DEGREES = 8;
const STEP_DEGREES = 0.1;
const NODATA = 65535;
const HEIGHT_SCALE = 0.001;
const ARRIVAL_SCALE = 1;
/** Spreading starts this far out; inside it the wave keeps its source height. */
const SOURCE_KM = 50;
const RECORD_STEP_S = 60;
const PERIOD_S = 20 * 60;
const DECAY_S = 60 * 60;

/** Metres of sea surface over the source; about 3 m at Mw 8, 8 m at Mw 8.4. */
function sourceHeight(mw: number): number {
  return 10 ** (0.5 * mw - 3.5);
}

const NORTH_TO_SOUTH = [...PORTS].sort((a, b) => b[1] - a[1]);

/** The coast's longitude at a latitude, joining the ports and level past the ends. */
function coastLon(lat: number): number {
  const ports = NORTH_TO_SOUTH;
  if (lat >= ports[0][1]) return ports[0][2];
  for (let i = 1; i < ports.length; i++) {
    const [, lat1, lon1] = ports[i - 1];
    const [, lat2, lon2] = ports[i];
    if (lat >= lat2) return lon1 + ((lat - lat1) / (lat2 - lat1)) * (lon2 - lon1);
  }
  return ports.at(-1)![2];
}

function wave(input: EarthquakeInput, lat: number, lon: number) {
  const km = haversineKm(input.lat0, input.lon0, lat, lon);
  return {
    height: sourceHeight(input.Mw) * Math.min(1, Math.sqrt(SOURCE_KM / Math.max(km, 1))),
    arrival: (km / WAVE_KM_PER_HOUR) * 3600,
  };
}

function header(input: EarthquakeInput, size: number, scale: number, unit: "m" | "s") {
  const round = (degrees: number) => Math.round(degrees * 10) / 10;
  const west = round(input.lon0 - HALF_SPAN_DEGREES);
  const north = round(input.lat0 + HALF_SPAN_DEGREES);
  return {
    west,
    east: round(west + (size - 1) * STEP_DEGREES),
    north,
    south: round(north - (size - 1) * STEP_DEGREES),
    width: size,
    height: size,
    scale,
    nodata: NODATA,
    unit,
  };
}

function grids(input: EarthquakeInput) {
  const size = Math.round((2 * HALF_SPAN_DEGREES) / STEP_DEGREES) + 1;
  const heights = new Uint16Array(size * size).fill(NODATA);
  const arrivals = new Uint16Array(size * size).fill(NODATA);
  const { west, north } = header(input, size, 1, "m");
  for (let row = 0; row < size; row++) {
    const lat = north - row * STEP_DEGREES;
    for (let col = 0; col < size; col++) {
      const lon = west + col * STEP_DEGREES;
      if (lon >= coastLon(lat)) continue;
      const { height, arrival } = wave(input, lat, lon);
      heights[row * size + col] = Math.min(NODATA - 1, Math.round(height / HEIGHT_SCALE));
      arrivals[row * size + col] = Math.min(NODATA - 1, Math.round(arrival / ARRIVAL_SCALE));
    }
  }
  return { size, heights, arrivals };
}

function stations(input: EarthquakeInput) {
  const arrivals = PORTS.map(([, lat, lon]) => wave(input, lat, lon).arrival);
  const duration = Math.min(Math.max(...arrivals) + 2 * 3600, 8 * 3600);
  const time = Array.from(
    { length: Math.floor(duration / RECORD_STEP_S) + 1 },
    (_, i) => i * RECORD_STEP_S,
  );
  return {
    time,
    stations: PORTS.map(([name, lat, lon]) => {
      const { height, arrival } = wave(input, lat, lon);
      const series = time.map((t) => {
        const since = t - arrival;
        if (since < 0) return 0;
        const swing =
          height * Math.sin((2 * Math.PI * since) / PERIOD_S) * Math.exp(-since / DECAY_S);
        return Math.round(swing * 1000) / 1000;
      });
      const peak = Math.max(...series);
      return {
        name,
        lon,
        lat,
        cell: { lon: Math.round((lon - 0.05) * 100) / 100, lat, depth: 20, distance: 5 },
        arrival: Math.round(arrival),
        peak,
        range: input.Mw >= 8.5 ? [Math.round(peak * 700) / 1000, peak] : null,
        series,
      };
    }),
    skipped: [],
  };
}

const TIDE_AMPLITUDE_M = 0.4;
const TIDE_PERIOD_S = 12.42 * 3600;

/** A single semidiurnal tide, in phase with the origin's clock. */
function tides(input: EarthquakeInput, records: ReturnType<typeof stations>) {
  const start = Date.parse(input.origin) / 1000;
  const tideAt = (t: number) =>
    Math.round(TIDE_AMPLITUDE_M * Math.cos((2 * Math.PI * (start + t)) / TIDE_PERIOD_S) * 1000) /
    1000;
  return {
    origin: input.origin,
    stations: records.stations.map((s) => {
      const series = records.time.map(tideAt);
      return {
        name: s.name,
        gauge: s.name.toLowerCase(),
        mhw: TIDE_AMPLITUDE_M,
        series,
        levels: {
          predicted: {
            arrival: tideAt(s.arrival),
            highest: Math.max(...series.map((v, i) => v + s.series[i])),
          },
          mhw: { arrival: TIDE_AMPLITUDE_M, highest: TIDE_AMPLITUDE_M + Math.max(...s.series) },
        },
      };
    }),
  };
}

export const jsonFile = (filename: string, body: unknown): CannedFile => ({
  filename,
  content_type: "application/json",
  body: `${JSON.stringify(body)}\n`,
});

export const gridFile = (filename: string, values: Uint16Array): CannedFile => ({
  filename,
  content_type: "application/octet-stream",
  body: littleEndian(values),
});

function littleEndian(values: Uint16Array): Uint8Array<ArrayBuffer> {
  const bytes = new DataView(new ArrayBuffer(values.length * 2));
  values.forEach((value, i) => {
    bytes.setUint16(i * 2, value, true);
  });
  return new Uint8Array(bytes.buffer);
}

const FRAME_STEP_S = 5 * 60;
const FRAME_SPAN_S = 4 * 3600;
const FRAME_STRIDE = 2;

/** Sea-surface frames in `write_frames`' signed square-root bytes: the ring the grids imply, ringing down. */
function frames(input: EarthquakeInput) {
  const size = Math.round((2 * HALF_SPAN_DEGREES) / STEP_DEGREES) + 1;
  const kept = Math.floor((size - 1) / FRAME_STRIDE) + 1;
  const time = Array.from({ length: FRAME_SPAN_S / FRAME_STEP_S + 1 }, (_, i) => i * FRAME_STEP_S);
  const scale = sourceHeight(input.Mw);
  const values = new Int8Array(time.length * kept * kept).fill(-128);
  const { west, north, south } = header(input, size, 1, "m");
  for (let row = 0; row < kept; row++) {
    const lat = north - row * FRAME_STRIDE * STEP_DEGREES;
    for (let col = 0; col < kept; col++) {
      const lon = west + col * FRAME_STRIDE * STEP_DEGREES;
      if (lon >= coastLon(lat)) continue;
      const { height, arrival } = wave(input, lat, lon);
      time.forEach((t, frame) => {
        const since = t - arrival;
        const surface =
          since < 0
            ? 0
            : height * Math.sin((2 * Math.PI * since) / PERIOD_S) * Math.exp(-since / DECAY_S);
        values[(frame * kept + row) * kept + col] = Math.round(
          Math.sign(surface) * Math.sqrt(Math.min(1, Math.abs(surface) / scale)) * 127,
        );
      });
    }
  }
  return {
    values,
    header: {
      west,
      east: Math.round((west + (kept - 1) * FRAME_STRIDE * STEP_DEGREES) * 10) / 10,
      north,
      south: Math.max(
        south,
        Math.round((north - (kept - 1) * FRAME_STRIDE * STEP_DEGREES) * 10) / 10,
      ),
      width: kept,
      height: kept,
      count: time.length,
      time,
      scale,
      encoding: "signed square root",
      nodata: -128,
      unit: "m",
      order: "frames in time, each in rows from north to south",
    },
  };
}

/** The forecast outputs for an input, by output name. */
export function forecastFiles(input: EarthquakeInput): Record<string, CannedFile> {
  const { size, heights, arrivals } = grids(input);
  const records = stations(input);
  const surface = frames(input);
  return {
    surface_frames: {
      filename: "frames.i8",
      content_type: "application/octet-stream",
      body: new Uint8Array(surface.values.buffer),
    },
    surface_frames_header: jsonFile("frames.json", surface.header),
    max_height_grid: gridFile("zmax.u16", heights),
    max_height_grid_header: jsonFile("zmax.json", header(input, size, HEIGHT_SCALE, "m")),
    arrival_time_grid: gridFile("arrival.u16", arrivals),
    arrival_time_grid_header: jsonFile("arrival.json", header(input, size, ARRIVAL_SCALE, "s")),
    station_records: jsonFile("stations.json", records),
    tides: jsonFile("tides.json", tides(input, records)),
  };
}
