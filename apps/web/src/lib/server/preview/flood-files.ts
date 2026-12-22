import { coastById } from "#lib/coasts.js";
import type { EarthquakeInput } from "#lib/schema/earthquake.js";

import type { CannedFile } from "./canned.js";
import { gridFile, jsonFile } from "./forecast-files.js";

/**
 * Stand-in flood files for the preview, in the worker's formats. The shore runs
 * straight down the middle of the coast's box and the water thins out inland.
 */

const CELLS_PER_DEGREE = 3600;
const KM_PER_CELL = 0.0309;
const SCALE = 0.001;
const NODATA = 65535;
/** Metres of water at the shore. */
const SHORE_DEPTH = 5;
/** Metres of mean high water above mean sea level. */
const HIGH_WATER = 0.27;
/** Kilometres from the shore to the furthest wet cell. */
const REACH = 1.4;

/** The inundation outputs for an input, by output name; none when it floods no coast. */
export function floodFiles({ flood }: EarthquakeInput): Record<string, CannedFile> {
  const coast = flood && coastById(flood.coast);
  if (!coast) return {};
  const { west, east, south, north } = coast.box;
  const width = Math.round((east - west) * CELLS_PER_DEGREE);
  const height = Math.round((north - south) * CELLS_PER_DEGREE);
  const depths = new Uint16Array(width * height).fill(NODATA);
  let wet = 0;
  for (let row = 0; row < height; row++) {
    const reach = (REACH / KM_PER_CELL) * (0.6 + 0.4 * Math.sin(row / 40));
    for (let cell = 0; cell < reach; cell++) {
      depths[row * width + Math.floor(width / 2) + cell] = Math.round(
        (SHORE_DEPTH * (1 - cell / reach)) / SCALE,
      );
      wet++;
    }
  }
  return {
    flood_grid: gridFile("flood.u16", depths),
    flood_grid_header: jsonFile("flood.json", {
      west,
      east,
      south,
      north,
      width,
      height,
      scale: SCALE,
      nodata: NODATA,
      unit: "m",
    }),
    flood_summary: jsonFile("flooding.json", {
      ...flood,
      sea_level: flood.datum === "mhw" ? HIGH_WATER : 0,
      seconds: 3 * 3600,
      area: Math.round(wet * KM_PER_CELL ** 2 * 100) / 100,
      deepest: SHORE_DEPTH,
      reach: REACH,
    }),
  };
}
