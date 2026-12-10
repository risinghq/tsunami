import { error } from "@sveltejs/kit";

import { computeRequestConfig } from "#lib/server/compute-api.js";

const RELAYED_HEADERS = ["content-type", "content-length", "content-disposition"];

// Grids and JSON shrink to about a quarter with gzip; PDFs and images are compressed already.
const COMPRESSIBLE = /^(?:application\/(?:octet-stream|json|geo\+json)|text\/)/u;

export interface RelayOptions {
  /** The message for each status the compute API may answer instead of a redirect. */
  refusals?: Record<number, string>;
  /** The browser's request, read for the encodings it accepts. */
  request?: Request;
  /** A Cache-Control value, for a file that never changes under its URL. */
  cacheControl?: string;
}

/**
 * Stream a file from private object storage through the web app. The compute
 * API answers `path` with a redirect to a signed URL. A status listed in
 * `refusals` becomes that error; any other non-redirect is a gateway error.
 * Only the file's own headers are relayed. A compressible file is gzipped on
 * the way when the browser accepts it: the host's upload is the slow link.
 */
export async function relayStoredFile(
  fetch: typeof globalThis.fetch,
  path: string,
  { refusals = {}, request, cacheControl }: RelayOptions = {},
): Promise<Response> {
  const { url, headers } = computeRequestConfig();
  const upstream = await fetch(`${url}${path}`, { headers, redirect: "manual" });

  const refusal = refusals[upstream.status];
  if (refusal !== undefined) error(upstream.status, refusal);

  const location = upstream.headers.get("location");
  if (upstream.status !== 307 || location === null) {
    error(502, "No se pudo preparar la descarga.");
  }

  const file = await fetch(location);
  if (!file.ok || file.body === null) error(502, "No se pudo leer el resultado.");

  const relayed = new Headers();
  for (const name of RELAYED_HEADERS) {
    const value = file.headers.get(name);
    if (value !== null) relayed.set(name, value);
  }
  if (cacheControl !== undefined) relayed.set("cache-control", cacheControl);

  if (!COMPRESSIBLE.test(relayed.get("content-type") ?? "")) {
    return new Response(file.body, { headers: relayed });
  }
  relayed.set("vary", "accept-encoding");
  if (!acceptsGzip(request)) return new Response(file.body, { headers: relayed });

  relayed.delete("content-length");
  relayed.set("content-encoding", "gzip");
  return new Response(file.body.pipeThrough(new CompressionStream("gzip")), { headers: relayed });
}

function acceptsGzip(request: Request | undefined): boolean {
  const accepted = request?.headers.get("accept-encoding") ?? "";
  return accepted.split(",").some((coding) => {
    const [name, ...params] = coding.trim().toLowerCase().split(";");
    return name === "gzip" && !params.some((param) => /^q=0(?:\.0*)?$/u.test(param.trim()));
  });
}
