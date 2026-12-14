import type { Preview } from "#lib/schema/compute.js";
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
  // The model places every source west of Greenwich, so the Pacific has no seam.
  const source = { ...input, lon0: input.lon0 > 0 ? input.lon0 - 360 : input.lon0 };
  return {
    calculation: sourceOf(source, model),
    travel_times: travelTimesOf(source, model),
  };
}
