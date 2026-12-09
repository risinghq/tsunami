import { viewer } from "#lib/server/admin.js";

import type { LayoutServerLoad } from "./$types";

export const load: LayoutServerLoad = ({ locals }) => ({
  user: locals.user ? viewer(locals.user) : null,
});
