import { ORIGIN } from "$app/env/private";
import { registerRelease } from "#lib/server/jobs/releases.js";

import type { RequestHandler } from "./$types";

// The release workflow asks GitHub for a token whose audience is the site's origin.
export const POST: RequestHandler = ({ request }) => registerRelease(request, ORIGIN, new Date());
