import { redirect } from "@sveltejs/kit";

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

// A signed-in user comes back to work, so the landing page is only for visitors.
export const load: PageServerLoad = async ({ locals, fetch }) => {
  if (locals.user) redirect(303, "/simulations");

  const [quakes, forecasts] = await Promise.all([
    orNull(listQuakes(fetch)),
    orNull(listForecasts(fetch)),
  ]);
  const inRange = quakes?.find((quake) => canSimulate(earthquakeFromQuake(quake)));

  return {
    recentQuakes: quakes?.slice(0, 3) ?? null,
    latestForecast: forecasts?.slice(0, 1) ?? null,
    reportPreset: inRange ? { number: inRange.number, values: earthquakeFromQuake(inRange) } : null,
  };
};
