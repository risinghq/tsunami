import { arrivals } from "#lib/server/estimate/index.js";
import { getEvent } from "#lib/server/events.js";

import type { PageServerLoad } from "./$types";

export const load: PageServerLoad = async ({ params }) => {
  const event = await getEvent(params.id);
  // A forecast's simulated times replace the quick estimate.
  const estimate = event.forecast === null && event.quake ? await arrivals(event.quake) : null;
  return { event, estimate };
};
