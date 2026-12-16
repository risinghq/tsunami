import { error } from "@sveltejs/kit";
import { env } from "cloudflare:workers";

import { GRID_FILE } from "#lib/schema/quake.js";
import { quakeKey, quakeNumber } from "#lib/server/quakes.js";
import { requireService } from "#lib/server/service-auth.js";

import type { RequestHandler } from "./$types";

// The quakes service sends each grid gzipped; the site serves the bytes as stored.
export const PUT: RequestHandler = async ({ request, params }) => {
  await requireService(request);
  const number = quakeNumber(params.number);
  if (!GRID_FILE.test(params.name)) error(422, "Not a grid file name");
  // R2 takes a stream only with a known length; a quake grid is small enough to buffer.
  const body = await request.arrayBuffer();
  if (body.byteLength === 0) error(422, "Empty grid");
  await env.FILES.put(quakeKey(number, params.name), body, {
    httpMetadata: { contentType: "application/octet-stream", contentEncoding: "gzip" },
  });
  return new Response(null, { status: 204 });
};
