import type { Preview, TravelTimes } from "#lib/schema/compute.js";
import type { EarthquakeInput } from "#lib/schema/earthquake.js";

import type { ModelData } from "./model-data.js";
import { sourceOf } from "./source.js";
import { travelTimesOf } from "./travel-times.js";

/**
 * The estimate of `packages/tsdhn/tsdhn/calculator.py`, which the engine runs
 * for a simulation. `estimates.json` in that package's tests holds both to the
 * same answers.
 */
export function estimateFrom(input: EarthquakeInput, model: ModelData): Preview {
  const source = { ...input, lon0: westOfGreenwich(input.lon0) };
  return {
    calculation: sourceOf(source, model),
    travel_times: travelTimesOf(source, model),
  };
}

/** An earthquake as a catalogue records it: degrees and a UTC instant. */
export interface Epicentre {
  lon: number;
  lat: number;
  origin: string;
}

/**
 * The first wave's arrival at each port from an epicentre under the sea, by the same rules as
 * the estimate. An epicentre on land has none: it raises no wave to time.
 */
export function arrivalsFrom(
  { lon, lat, origin }: Epicentre,
  model: ModelData,
): TravelTimes | null {
  const lon0 = westOfGreenwich(lon);
  if (model.heightAt(lon0, lat) > 0) return null;
  return travelTimesOf({ lon0, lat0: lat, origin }, model);
}

/** The model places every source west of Greenwich, so the Pacific has no seam. */
function westOfGreenwich(lon: number): number {
  return lon > 0 ? lon - 360 : lon;
}
