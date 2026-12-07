import { isAdmin } from "#lib/server/admin.js";

import type { LayoutServerLoad } from "./$types";

// The quake pages are public; the (member) group below holds the pages that need a user.
export const load: LayoutServerLoad = ({ locals }) => ({
  user: locals.user
    ? { name: locals.user.name, email: locals.user.email, admin: isAdmin(locals.user) }
    : null,
});
