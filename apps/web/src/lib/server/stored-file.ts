import { error } from "@sveltejs/kit";

import { computeRequestConfig } from "#lib/server/compute-api.js";

const RELAYED_HEADERS = ["content-type", "content-length", "content-disposition"];

/**
 * Stream a file from private object storage through the web app. The compute
 * API answers `path` with a redirect to a signed URL. `refusals` gives the
 * message for each status the compute API may answer instead; any other
 * answer is a gateway error. Only the file's own headers are relayed.
 */
export async function relayStoredFile(
  fetch: typeof globalThis.fetch,
  path: string,
  refusals: Record<number, string> = {},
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
  return new Response(file.body, { headers: relayed });
}
