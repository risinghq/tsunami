import { listPublicSimulations } from "#lib/server/simulations.js";
import { summarize } from "#lib/simulation-summary.js";

import type { PageServerLoad } from "./$types";

export const load: PageServerLoad = async () => {
  const simulations = await listPublicSimulations(new Date());
  return { simulations: simulations.map(summarize) };
};
