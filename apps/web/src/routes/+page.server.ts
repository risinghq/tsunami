import { redirect } from "@sveltejs/kit";

import type { PageServerLoad } from "./$types";

// The quake reports are the public face of the site; simulations need an account.
export const load: PageServerLoad = ({ locals }) => {
  redirect(303, locals.user ? "/simulations" : "/quakes");
};
