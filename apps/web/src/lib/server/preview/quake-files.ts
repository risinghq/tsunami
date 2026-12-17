import type { Quake } from "#lib/schema/quake.js";

import type { CannedFile } from "./canned.js";
import { gridFile, jsonFile } from "./forecast-files.js";
import { haversineKm } from "./ports.js";

/**
 * Stand-in shaking maps for the preview, in the worker's formats. Shaking
 * falls with distance by one attenuation law; it shows the page, not a map.
 */

const STEP_DEGREES = 0.05;
// The worker's rule for a map's extent: it reaches as far as the median PGA stays above about
// intensity 2, searched in 5 km steps and kept between 100 and 1000 km.
const FLOOR = 0.014;
const RADIUS_STEP_KM = 5;
const NEAREST_KM = 100;
const FARTHEST_KM = 1000;
const KM_PER_DEGREE = 111.2;
const NODATA = 65535;
const ACCELERATION_SCALE = 0.001;
const INTENSITY_SCALE = 0.01;
const SIGMA_SCALE = 0.001;
const SIGMA_LN = 0.6;
const G = 9.81;
const HOUR_MS = 3_600_000;

/** Spectral acceleration at each period, as a multiple of the PGA. */
const PERIODS = [
  { name: "pga", period: 0, factor: 1 },
  { name: "psa0.3", period: 0.3, factor: 2.2 },
  { name: "psa1", period: 1, factor: 0.9 },
  { name: "psa3", period: 3, factor: 0.25 },
];

interface Event {
  number: number;
  hoursAgo: number;
  lon: number;
  lat: number;
  /** Metres below sea level. */
  depth: number;
  magnitude: number;
  regime: string;
}

const MAPPED: Event[] = [
  {
    // The IGP's record of the forecast pv0000pr01: same origin, 35 km away, so the two join.
    number: 412,
    hoursAgo: 5,
    lon: -76.7,
    lat: -13.6,
    depth: 40e3,
    magnitude: 7.9,
    regime: "interface",
  },
  {
    number: 405,
    hoursAgo: 52,
    lon: -71.9,
    lat: -15.8,
    depth: 120e3,
    magnitude: 4.8,
    regime: "slab",
  },
];

const FAILED: Event = {
  number: 398,
  hoursAgo: 130,
  // Off Paita, under the sea: with no forecast, its page shows the estimated arrivals.
  lon: -81.5,
  lat: -5.2,
  depth: 30e3,
  magnitude: 5.2,
  regime: "crustal",
};

/** Stations, as [code, lat, lon]. */
const STATIONS: [string, number, number][] = [
  ["LIM01", -12.06, -77.04],
  ["CAL01", -12.05, -77.15],
  ["ICA01", -14.07, -75.73],
  ["HUA01", -12.07, -75.21],
  ["ARE01", -16.4, -71.54],
  ["CUS01", -13.52, -71.97],
  ["MOQ01", -17.19, -70.93],
  ["PUN01", -15.84, -70.02],
  ["TAC01", -18.01, -70.25],
  ["PIU01", -5.19, -80.63],
];

/**
 * Median PGA in m/s² at a hypocentral distance in kilometres. The anelastic term brings the floor
 * near where the worker's Zhao (2006) law puts it: 265 km for event 405.
 */
function pga(magnitude: number, km: number): number {
  return G * 10 ** (0.3 * magnitude - 1.4 * Math.log10(km + 15) - 0.00217 * km - 0.3);
}

/** Degrees from the epicentre to the map's edge. */
function halfSpan(event: Event): number {
  let reach = 0;
  for (let km = 0; km <= FARTHEST_KM; km += RADIUS_STEP_KM) {
    if (pga(event.magnitude, Math.hypot(km, event.depth / 1000)) >= FLOOR) reach = km;
  }
  const km = Math.min(FARTHEST_KM, Math.max(NEAREST_KM, reach));
  return Math.ceil(km / KM_PER_DEGREE / STEP_DEGREES) * STEP_DEGREES;
}

/** Intensity from PGA by Worden and others (2012). */
function intensity(acceleration: number): number {
  const cms2 = Math.max(acceleration * 100, 1e-3);
  const log = Math.log10(cms2);
  const mmi = log <= 1.57 ? 1.78 + 1.55 * log : -1.6 + 3.7 * log;
  return Math.min(10, Math.max(1, mmi));
}

function hypocentralKm(event: Event, lat: number, lon: number): number {
  return Math.hypot(haversineKm(event.lat, event.lon, lat, lon), event.depth / 1000);
}

/** A small residual that is the same on every run, from the station's code. */
function residual(code: string, period: number): number {
  let hash = period * 7919;
  for (const char of code) hash = (hash * 31 + char.charCodeAt(0)) % 1009;
  return (hash / 1009 - 0.5) * 0.8;
}

const round = (value: number, places: number) => Math.round(value * 10 ** places) / 10 ** places;

function header(event: Event, size: number, scale: number, unit: "MMI" | "m/s²" | "ln") {
  const west = round(event.lon - halfSpan(event), 2);
  const north = round(event.lat + halfSpan(event), 2);
  return {
    west,
    east: round(west + (size - 1) * STEP_DEGREES, 2),
    north,
    south: round(north - (size - 1) * STEP_DEGREES, 2),
    width: size,
    height: size,
    scale,
    nodata: NODATA,
    unit,
  };
}

function encode(value: number, scale: number): number {
  return Math.min(NODATA - 1, Math.max(0, Math.round(value / scale)));
}

function fillGrid(event: Event, size: number, at: (km: number) => number, scale: number) {
  const values = new Uint16Array(size * size);
  const { west, north } = header(event, size, scale, "ln");
  for (let row = 0; row < size; row++) {
    for (let col = 0; col < size; col++) {
      const km = hypocentralKm(event, north - row * STEP_DEGREES, west + col * STEP_DEGREES);
      values[row * size + col] = encode(at(km), scale);
    }
  }
  return values;
}

/** The stations near enough to record the event, with what each saw at a period. */
function stationsOf(event: Event, period: number, factor: number) {
  const reach = halfSpan(event) * KM_PER_DEGREE;
  const features = STATIONS.flatMap(([code, lat, lon]) => {
    const km = hypocentralKm(event, lat, lon);
    if (km > reach) return [];
    const predicted = factor * pga(event.magnitude, km);
    const error = residual(code, period);
    const observed = predicted * Math.exp(error);
    return [
      {
        type: "Feature",
        geometry: { type: "Point", coordinates: [lon, lat] },
        properties: {
          station: code,
          observed: round(observed, 4),
          predicted: round(predicted, 4),
          residual: round(error, 3),
          distance: Math.round(km * 1000),
          ...(period === 0 ? { intensity: round(intensity(observed), 1) } : {}),
        },
      },
    ];
  });
  return { type: "FeatureCollection", features };
}

function filesOf(event: Event): Record<string, CannedFile> {
  const size = Math.round((2 * halfSpan(event)) / STEP_DEGREES) + 1;
  const sigma = new Uint16Array(size * size).fill(encode(SIGMA_LN, SIGMA_SCALE));
  const files: Record<string, CannedFile> = {};
  for (const { name, period, factor } of PERIODS) {
    const at = (km: number) => factor * pga(event.magnitude, km);
    files[`${name}.json`] = jsonFile(
      `${name}.json`,
      header(event, size, ACCELERATION_SCALE, "m/s²"),
    );
    files[`${name}.u16`] = gridFile(`${name}.u16`, fillGrid(event, size, at, ACCELERATION_SCALE));
    files[`${name}-sigma.json`] = jsonFile(
      `${name}-sigma.json`,
      header(event, size, SIGMA_SCALE, "ln"),
    );
    files[`${name}-sigma.u16`] = gridFile(`${name}-sigma.u16`, sigma);
    files[`${name}.geojson`] = jsonFile(`${name}.geojson`, stationsOf(event, period, factor));
  }
  const mmi = (km: number) => intensity(pga(event.magnitude, km));
  files["mmi.json"] = jsonFile("mmi.json", header(event, size, INTENSITY_SCALE, "MMI"));
  files["mmi.u16"] = gridFile("mmi.u16", fillGrid(event, size, mmi, INTENSITY_SCALE));
  files["map.json"] = jsonFile("map.json", {
    projection: { kind: "mercator" },
    layers: [{ kind: "grid", path: "mmi", range: [1, 10] }],
  });
  return files;
}

function summaryOf(event: Event, now: number, files: Record<string, CannedFile>): Quake {
  const origin = new Date(now - event.hoursAgo * HOUR_MS);
  const records = stationsOf(event, 0, 1).features;
  const largest = Math.max(...records.map((f) => f.properties.observed));
  return {
    number: event.number,
    origin: origin.toISOString(),
    lon: event.lon,
    lat: event.lat,
    depth: event.depth,
    magnitude: event.magnitude,
    regime: event.regime,
    stations: records.length + 2,
    records: records.length,
    largest_intensity: round(intensity(largest), 1),
    largest_pga: round(largest, 4),
    files: Object.keys(files).sort(),
    mapped_at: new Date(origin.getTime() + 0.5 * HOUR_MS).toISOString(),
  };
}

export interface PreviewQuake {
  summary: Quake;
  files: Record<string, CannedFile>;
}

/** The preview's quakes, newest first, with origins set back from `now`. */
export function previewQuakes(now = Date.now()): PreviewQuake[] {
  const mapped = MAPPED.map((event) => {
    const files = filesOf(event);
    return { summary: summaryOf(event, now, files), files };
  });
  const failedOrigin = new Date(now - FAILED.hoursAgo * HOUR_MS);
  const failed: PreviewQuake = {
    summary: {
      number: FAILED.number,
      origin: failedOrigin.toISOString(),
      lon: FAILED.lon,
      lat: FAILED.lat,
      depth: FAILED.depth,
      magnitude: FAILED.magnitude,
      regime: FAILED.regime,
      stations: 3,
      records: 0,
      files: [],
      error: "IGP listed no records for this event (preview failure)",
      mapped_at: new Date(failedOrigin.getTime() + HOUR_MS).toISOString(),
    },
    files: {},
  };
  return [...mapped, failed];
}
