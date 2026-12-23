import { error, redirect } from "@sveltejs/kit";

import { MOVED_DOCS } from "#lib/docs.js";

import type { PageServerLoad } from "./$types";

// A guide page of its own always wins over this route, so only unknown slugs arrive here.
export const load: PageServerLoad = ({ params }) => {
  const target = MOVED_DOCS[params.slug];
  if (target) redirect(308, target);
  error(404, "Página no encontrada");
};
