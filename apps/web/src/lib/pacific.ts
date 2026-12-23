import mask from "./data/land.json";

/** A coarse grid of land and sea, row by row from the north. `scripts/land.ts` writes it. */
export interface LandMask {
  /** The grid's western and northern edges, in degrees. */
  west: number;
  north: number;
  /** The side of a cell, in degrees. */
  step: number;
  /** Runs of cells from the west, sea first and then by turns. */
  rows: number[][];
}

export interface Place {
  lat: number;
  lon: number;
}

const LAND: LandMask = mask;
const EARTH_RADIUS_KM = 6371;
export const KM_PER_DEGREE = (EARTH_RADIUS_KM * Math.PI) / 180;

const radians = (degrees: number) => (degrees * Math.PI) / 180;

/** Whether land covers a place. Beyond the grid there is only sea. */
export function isLand({ lat, lon }: Place): boolean {
  const runs = LAND.rows[Math.floor((LAND.north - lat) / LAND.step)] ?? [];
  let ahead = Math.floor((lon - LAND.west) / LAND.step);
  if (ahead < 0) return false;
  const run = runs.findIndex((length) => (ahead -= length) < 0);
  return run % 2 === 1;
}

/** Great-circle distance in km. */
export function kilometresBetween(from: Place, to: Place): number {
  const half =
    Math.sin(radians(to.lat - from.lat) / 2) ** 2 +
    Math.cos(radians(from.lat)) *
      Math.cos(radians(to.lat)) *
      Math.sin(radians(to.lon - from.lon) / 2) ** 2;
  return 2 * EARTH_RADIUS_KM * Math.asin(Math.sqrt(half));
}

/** A flat map of the coast: a degree is as long to the east as to the north. */
export interface SeaView {
  /** Pixels in a degree. */
  scale: number;
  /** The place at the top left corner. */
  origin: Place;
}

/** Fits the parallels from `north` to `south` in `height`, with the meridian `lon` at `x` pixels. */
export function seaView(
  height: number,
  { north, south, lon, x }: { north: number; south: number; lon: number; x: number },
): SeaView {
  const scale = height / (north - south);
  return { scale, origin: { lat: north, lon: lon - x / scale } };
}

export function toPixels({ scale, origin }: SeaView, { lat, lon }: Place) {
  return { x: (lon - origin.lon) * scale, y: (origin.lat - lat) * scale };
}

export function toPlace({ scale, origin }: SeaView, x: number, y: number): Place {
  return { lat: origin.lat - y / scale, lon: origin.lon + x / scale };
}
