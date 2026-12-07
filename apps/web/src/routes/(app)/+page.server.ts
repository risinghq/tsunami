import { redirect } from "@sveltejs/kit";

import type { PageServerLoad } from "./$types";

// A signed-in user comes back to work, so the landing page is only for visitors.
export const load: PageServerLoad = ({ locals }) => {
  if (locals.user) redirect(303, "/simulations");
};
