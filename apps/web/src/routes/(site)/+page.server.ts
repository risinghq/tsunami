import { canSimulate, earthquakeFromQuake } from "#lib/schema/earthquake.js";
import { listForecasts } from "#lib/server/forecasts.js";
import { listQuakes } from "#lib/server/quakes.js";

import type { PageServerLoad } from "./$types";

/** A feed that fails hides its own rows on the landing page, never the page. */
async function orNull<T>(read: Promise<T>): Promise<T | null> {
  try {
    return await read;
  } catch {
    return null;
  }
}

export const load: PageServerLoad = async () => {
  const [quakes, forecasts] = await Promise.all([orNull(listQuakes()), orNull(listForecasts())]);
  const inRange = quakes?.find((quake) => canSimulate(earthquakeFromQuake(quake)));

  return {
    recentQuakes: quakes?.slice(0, 3) ?? null,
    latestForecast: forecasts?.slice(0, 1) ?? null,
    reportPreset: inRange ? { number: inRange.number, values: earthquakeFromQuake(inRange) } : null,
  };
};
