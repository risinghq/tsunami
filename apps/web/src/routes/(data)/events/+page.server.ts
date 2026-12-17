import { error } from "@sveltejs/kit";

import { quakePage } from "#lib/quakes.js";
import { listEvents } from "#lib/server/events.js";

import type { PageServerLoad } from "./$types";

export const load: PageServerLoad = async ({ url }) => {
  const page = quakePage(await listEvents(), url.searchParams.get("page"));
  if (page === null) error(404, "Esa página de sismos no existe");
  return page;
};
