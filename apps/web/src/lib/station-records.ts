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

export function parseStationRecords(document: unknown): StationRecords {
  const d = document as Partial<StationRecords> | null;
  if (!d || !Array.isArray(d.time) || !Array.isArray(d.stations)) {
    throw new Error("The station records are incomplete");
  }
  for (const station of d.stations) {
    if (station.series?.length !== d.time.length) {
      throw new Error(`The record of ${station.name} does not match its times`);
    }
  }
  return { time: d.time, stations: d.stations, skipped: d.skipped ?? [] };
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
