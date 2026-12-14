import { error } from "@sveltejs/kit";

import { computeRequestConfig } from "#lib/server/compute-api.js";

const RELAYED_HEADERS = ["content-type", "content-length", "content-disposition"];

export interface DownloadOptions {
  /** The message for each status the compute API may answer instead of a redirect. */
  refusals?: Record<number, string>;
}

/**
 * Answer a download of an output. The compute API answers `path` with a
 * redirect to a signed URL for a file in private object storage, or with the
 * JSON itself for an output the job row keeps. A status listed in
 * `refusals` becomes that error; any other non-redirect is a gateway error.
 *
 * A browser goes to an https store (R2) itself, so the bytes never pass
 * through this server; the store serves grids and JSON gzipped and allows this
 * site's origin. The API's Cache-Control is kept, since the signed URL
 * outlives it. The bundled store of local development signs plain http URLs
 * and allows no other origin, so this server relays those.
 */
export async function downloadStoredFile(
  fetch: typeof globalThis.fetch,
  path: string,
  { refusals = {} }: DownloadOptions = {},
): Promise<Response> {
  const { url, headers } = computeRequestConfig();
  const upstream = await fetch(`${url}${path}`, { headers, redirect: "manual" });

  const refusal = refusals[upstream.status];
  if (refusal !== undefined) error(upstream.status, refusal);
  // A small output kept with the job row comes back as the body itself.
  if (upstream.status === 200 && upstream.body !== null) return passOn(upstream);

  const location = upstream.headers.get("location");
  if (upstream.status !== 307 || location === null) {
    error(502, "No se pudo preparar la descarga.");
  }

  const kept = new Headers();
  const cacheControl = upstream.headers.get("cache-control");
  if (cacheControl !== null) kept.set("cache-control", cacheControl);

  if (location.startsWith("http://")) return relay(fetch, location, kept);
  kept.set("location", location);
  return new Response(null, { status: 302, headers: kept });
}

function passOn(upstream: Response): Response {
  const headers = new Headers();
  for (const name of [...RELAYED_HEADERS, "cache-control"]) {
    const value = upstream.headers.get(name);
    if (value !== null) headers.set(name, value);
  }
  if (upstream.headers.has("content-encoding")) headers.delete("content-length");
  return new Response(upstream.body, { headers });
}

async function relay(
  fetch: typeof globalThis.fetch,
  location: string,
  headers: Headers,
): Promise<Response> {
  const file = await fetch(location);
  if (!file.ok || file.body === null) error(502, "No se pudo leer el resultado.");

  for (const name of RELAYED_HEADERS) {
    const value = file.headers.get(name);
    if (value !== null) headers.set(name, value);
  }
  // fetch has already decoded a gzipped object, so its stored length is wrong.
  if (file.headers.has("content-encoding")) headers.delete("content-length");
  return new Response(file.body, { headers });
}
