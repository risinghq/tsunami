import { getEvent } from "#lib/server/events.js";

import type { PageServerLoad } from "./$types";

export const load: PageServerLoad = async ({ params }) => ({ event: await getEvent(params.id) });
