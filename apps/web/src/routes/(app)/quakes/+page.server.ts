import { error } from "@sveltejs/kit";

import { quakePage } from "#lib/quakes.js";
import { listQuakes } from "#lib/server/quakes.js";

import type { PageServerLoad } from "./$types";

export const load: PageServerLoad = async ({ fetch, url }) => {
  const page = quakePage(await listQuakes(fetch), url.searchParams.get("page"));
  if (page === null) error(404, "Esa página de sismos no existe");
  return page;
};
