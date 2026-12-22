import { z } from "zod";

import { type Grid, parseGrid, type Ramp } from "#lib/forecast-grid.js";
import type { RunFile } from "#lib/run-outputs.js";

/**
 * A quake map's layers, as `tsunami.strongmotion.write` names its files. Each
 * grid sits in `<grid>.json` and `<grid>.u16`; the stations of its period in
 * `<stations>.geojson`. Intensity is derived from PGA, so it shows the PGA
 * stations.
 */
export const QUAKE_LAYERS = [
  { grid: "mmi", stations: "pga", label: "Intensidad" },
  { grid: "pga", stations: "pga", label: "PGA" },
  { grid: "psa0.3", stations: "psa0.3", label: "PSA 0.3 s" },
  { grid: "psa1", stations: "psa1", label: "PSA 1 s" },
  { grid: "psa3", stations: "psa3", label: "PSA 3 s" },
] as const;

export type QuakeLayer = (typeof QUAKE_LAYERS)[number];

const FILE_KINDS: Partial<Record<string, { what: string; kind: string }>> = {
  u16: { what: "Grilla", kind: "u16" },
  json: { what: "Cabecera de la grilla", kind: "JSON" },
  geojson: { what: "Estaciones", kind: "GeoJSON" },
};

/** A quake map's file, named by what it holds. The name splits at its last dot: `psa0.3-sigma.u16`. */
export function quakeFile(name: string): RunFile {
  if (name === "map.json") return { name, label: "Composición del mapa", kind: "JSON" };
  const dot = name.lastIndexOf(".");
  const [grid, sigma] = name.slice(0, dot).split("-");
  const layer = QUAKE_LAYERS.find((candidate) => candidate.grid === grid);
  const file = FILE_KINDS[name.slice(dot + 1)];
  if (!layer || !file) return { name, label: name, kind: "" };
  const quantity = sigma ? `${layer.label}, incertidumbre` : layer.label;
  return { name, label: `${file.what}: ${quantity}`, kind: file.kind };
}

/** The layers whose files a map has, in display order. */
export function layersOf(files: string[]): QuakeLayer[] {
  const names = new Set(files);
  return QUAKE_LAYERS.filter(
    (layer) =>
      names.has(`${layer.grid}.json`) &&
      names.has(`${layer.grid}.u16`) &&
      names.has(`${layer.stations}.geojson`),
  );
}

export interface QuakeStation {
  station: string;
  lon: number;
  lat: number;
  /** m/s². */
  observed: number;
  /** The model's median before the stations condition it, in m/s². */
  predicted: number;
  /** ln(observed / predicted). */
  residual: number;
  /** Hypocentral distance in metres. */
  distance: number;
  /** MMI from the observed PGA; only on the PGA stations. */
  intensity?: number;
}

const stationsSchema = z.object({
  type: z.literal("FeatureCollection"),
  features: z.array(
    z.object({
      geometry: z.object({ coordinates: z.tuple([z.number(), z.number()]) }),
      properties: z.object({
        station: z.string(),
        observed: z.number(),
        predicted: z.number(),
        residual: z.number(),
        distance: z.number(),
        intensity: z.number().optional(),
      }),
    }),
  ),
});

/** The stations of a map's GeoJSON file, nearest first. */
export function parseQuakeStations(document: unknown): QuakeStation[] {
  const result = stationsSchema.safeParse(document);
  if (!result.success) throw new Error("The station file is incomplete");
  return result.data.features
    .map(({ geometry, properties }) => ({
      ...properties,
      lon: geometry.coordinates[0],
      lat: geometry.coordinates[1],
    }))
    .sort((a, b) => a.distance - b.distance);
}

export interface QuakeLayerData {
  grid: Grid;
  stations: QuakeStation[];
}

/**
 * One layer: its header and stations come with the page in `documents`; only
 * the grid's bytes are read from `base`, the page's `/files` route.
 */
export async function loadQuakeLayer(
  fetch: typeof globalThis.fetch,
  base: string,
  layer: QuakeLayer,
  documents: Record<string, unknown>,
): Promise<QuakeLayerData> {
  const name = `${layer.grid}.u16`;
  const response = await fetch(`${base}/${name}`);
  if (!response.ok) throw new Error(`${name} answered ${response.status}`);
  return {
    grid: parseGrid(documents[`${layer.grid}.json`], await response.arrayBuffer()),
    stations: parseQuakeStations(documents[`${layer.stations}.geojson`]),
  };
}

// USGS ShakeMap's intensity colours, from 0 (white) through I to X.
export const INTENSITY_RAMP: Ramp = {
  stops: [
    [255, 255, 255],
    [255, 255, 255],
    [191, 204, 255],
    [160, 230, 255],
    [128, 255, 255],
    [122, 255, 147],
    [255, 255, 0],
    [255, 200, 0],
    [255, 145, 0],
    [255, 0, 0],
    [200, 0, 0],
  ],
};

/** The top of the intensity scale; with INTENSITY_RAMP, MMI n gets stop n. */
export const INTENSITY_TOP = 10;

// ColorBrewer YlOrRd: weak shaking pale, strong shaking dark red.
export const SHAKING_RAMP: Ramp = {
  stops: [
    [255, 255, 178],
    [254, 204, 92],
    [253, 141, 60],
    [240, 59, 32],
    [189, 0, 38],
  ],
};

const ROMAN = ["I", "II", "III", "IV", "V", "VI", "VII", "VIII", "IX", "X"];

/** "VI": an intensity rounded to its Roman degree, from I to X. */
export function formatIntensity(mmi: number): string {
  return ROMAN[Math.min(10, Math.max(1, Math.round(mmi))) - 1];
}

const accelerationFormat = new Intl.NumberFormat("es-PE", { maximumSignificantDigits: 3 });

/** "12.3 cm/s²": IGP reports acceleration in cm/s² (gal); the maps store m/s². */
export function formatAcceleration(metresPerSecond2: number): string {
  return `${accelerationFormat.format(metresPerSecond2 * 100)} cm/s²`;
}

/** "15 km" from metres. */
export function formatDepth(metres: number): string {
  return `${Math.round(metres / 1000)} km`;
}

const REGIMES: Record<string, string> = {
  crustal: "Cortical",
  interface: "Interplaca",
  slab: "Intraplaca",
};

/** The tectonic setting in Spanish, or null when the map has none. */
export function regimeLabel(regime: string | null | undefined): string | null {
  if (regime === null || regime === undefined || regime === "") return null;
  return REGIMES[regime] ?? regime;
}

const QUAKES_PER_PAGE = 50;

/** IGP reports in Peru time, so the list groups and reads the clock there. */
const PERU_TIME = "America/Lima";
const dayKey = new Intl.DateTimeFormat("en-CA", { timeZone: PERU_TIME });
const dayLabel = new Intl.DateTimeFormat("es-PE", { timeZone: PERU_TIME, dateStyle: "full" });
const clock = new Intl.DateTimeFormat("es-PE", {
  timeZone: PERU_TIME,
  hour: "2-digit",
  minute: "2-digit",
  hourCycle: "h23",
});

export interface QuakeDay<T> {
  /** YYYY-MM-DD in Peru time. */
  day: string;
  /** "Martes, 8 de diciembre de 2026". */
  label: string;
  quakes: T[];
}

/** Consecutive quakes on the same Peru calendar day, in the order given. */
export function groupByDay<T extends { origin: string }>(quakes: T[]): QuakeDay<T>[] {
  const days: QuakeDay<T>[] = [];
  for (const quake of quakes) {
    const origin = new Date(quake.origin);
    const day = dayKey.format(origin);
    const last = days.at(-1);
    if (last?.day === day) last.quakes.push(quake);
    else {
      const label = dayLabel.format(origin);
      days.push({ day, label: label.charAt(0).toUpperCase() + label.slice(1), quakes: [quake] });
    }
  }
  return days;
}

/** "14:05" in Peru time. */
export function formatPeruClock(date: Date): string {
  return clock.format(date);
}

export interface QuakePage<T> {
  quakes: T[];
  page: number;
  pages: number;
}

/** The requested page of a list, or null when the request names no page the list has. */
export function quakePage<T>(quakes: T[], requested: string | null): QuakePage<T> | null {
  const pages = Math.max(1, Math.ceil(quakes.length / QUAKES_PER_PAGE));
  if (requested !== null && !/^[1-9]\d*$/u.test(requested)) return null;
  const page = requested === null ? 1 : Number(requested);
  if (page > pages) return null;
  const start = (page - 1) * QUAKES_PER_PAGE;
  return { quakes: quakes.slice(start, start + QUAKES_PER_PAGE), page, pages };
}
