import { z } from "zod";

import { formatHeight, formatHeightRange } from "./format";

/** The sea level the forecast recorded at each station, from `stations.json`. */
export interface StationRecord {
  name: string;
  lon: number;
  lat: number;
  /** The sea cell that stands for the station. */
  cell: { lon: number; lat: number; depth: number; distance: number };
  /** Seconds from the earthquake to the first 1 cm, or null if it never came. */
  arrival: number | null;
  /** Highest sea level, in metres. */
  peak: number;
  /** Lowest and highest peak over two rupture sizes, from Mw 8.5; null below it. */
  range: [number, number] | null;
  /** Sea level in metres at each time. */
  series: number[];
}

export interface StationRecords {
  /** Seconds from the earthquake. */
  time: number[];
  stations: StationRecord[];
  /** Stations with no sea cell near enough to record them. */
  skipped: string[];
}

/** A station's highest sea level, as a range where the rupture size changes it. */
export function formatPeak({ peak, range }: Pick<StationRecord, "peak" | "range">): string {
  return range ? formatHeightRange(...range) : formatHeight(peak);
}

/** The station the wave reached first, or null when it reached none. */
export function firstReached(stations: readonly StationRecord[]): StationRecord | null {
  const reached = stations.filter((station) => station.arrival !== null);
  return reached.toSorted((a, b) => (a.arrival ?? 0) - (b.arrival ?? 0)).at(0) ?? null;
}

/** The station with the highest sea level, or null without stations. */
export function highestPeak(stations: readonly StationRecord[]): StationRecord | null {
  return stations.toSorted((a, b) => b.peak - a.peak).at(0) ?? null;
}

const point = { lon: z.number(), lat: z.number() };

const stationRecordsSchema = z.object({
  time: z.array(z.number()),
  stations: z.array(
    z.object({
      name: z.string(),
      ...point,
      cell: z.object({ ...point, depth: z.number(), distance: z.number() }),
      arrival: z.number().nullable(),
      peak: z.number(),
      // Forecasts stored before the range existed have none.
      range: z.tuple([z.number(), z.number()]).nullable().default(null),
      series: z.array(z.number()),
    }),
  ),
  skipped: z.array(z.string()).default([]),
}) satisfies z.ZodType<StationRecords>;

export function parseStationRecords(document: unknown): StationRecords {
  const parsed = stationRecordsSchema.safeParse(document);
  if (!parsed.success) throw new Error("The station records are incomplete");
  const records = parsed.data;
  for (const station of records.stations) {
    if (station.series.length !== records.time.length) {
      throw new Error(`The record of ${station.name} does not match its times`);
    }
  }
  return records;
}

export interface ChartScale {
  width: number;
  height: number;
  /** Seconds at the right edge. */
  duration: number;
  /** Metres at the top edge; the bottom edge is its negative. */
  amplitude: number;
}

/** An SVG path of a record with time along x and sea level up. */
export function seriesPath(time: number[], series: number[], scale: ChartScale): string {
  const x = (t: number) => (t / scale.duration) * scale.width;
  const y = (v: number) => scale.height / 2 - (v / scale.amplitude) * (scale.height / 2);
  return series
    .map((v, i) => `${i === 0 ? "M" : "L"}${x(time[i]).toFixed(1)} ${y(v).toFixed(1)}`)
    .join("");
}

/** A round amplitude just above the largest swing of the record, in metres. */
export function chartAmplitude(series: number[]): number {
  const swing = Math.max(...series.map(Math.abs), 0.01);
  const magnitude = 10 ** Math.floor(Math.log10(swing));
  const step = [1, 2, 5, 10].find((m) => m * magnitude >= swing) ?? 10;
  return step * magnitude;
}
