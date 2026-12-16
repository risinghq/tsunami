import { error } from "@sveltejs/kit";
import { env } from "cloudflare:workers";

import { GRID_FILE } from "#lib/schema/quake.js";
import { getQuake, quakeKey, quakeNumber } from "#lib/server/quakes.js";

import type { RequestHandler } from "./$types";

const MISSING = "Este archivo no está disponible.";

// A later map of the same event replaces its files under the same names.
const GRID_CACHE = "public, max-age=300";

export const GET: RequestHandler = async ({ params }) => {
  const number = quakeNumber(params.number);
  const { files, documents } = await getQuake(number);
  const name = params.name;
  if (!files.includes(name)) error(404, MISSING);
  if (!GRID_FILE.test(name)) {
    if (!(name in documents)) error(404, MISSING);
    return Response.json(documents[name], { headers: { "cache-control": "no-cache" } });
  }
  const object = await env.FILES.get(quakeKey(number, name));
  if (object === null) error(404, MISSING);
  const headers = new Headers({
    "content-type": object.httpMetadata?.contentType ?? "application/octet-stream",
    "content-disposition": `attachment; filename="${number}-${name}"`,
    "cache-control": GRID_CACHE,
  });
  const encoding = object.httpMetadata?.contentEncoding;
  if (encoding === undefined) return new Response(object.body, { headers });
  // The stored bytes are already gzipped; the runtime must not encode them again.
  headers.set("content-encoding", encoding);
  return new Response(object.body, { headers, encodeBody: "manual" });
};
