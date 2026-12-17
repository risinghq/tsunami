import { joinEvents } from "#lib/events.js";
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
  // A forecast IGP also mapped lives under IGP's number, so the link needs the join.
  const latest = forecasts && joinEvents(quakes ?? [], forecasts).find((event) => event.forecast);

  return {
    recentQuakes: quakes?.slice(0, 3) ?? null,
    latestForecast: forecasts && (latest?.forecast ? [{ ...latest.forecast, id: latest.id }] : []),
    reportPreset: inRange ? { number: inRange.number, values: earthquakeFromQuake(inRange) } : null,
  };
};
