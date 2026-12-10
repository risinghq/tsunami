import { error } from "@sveltejs/kit";
import type { Quake, QuakeDetail } from "@tsdhn/api-client";

import { computeClient } from "#lib/server/compute-api.js";

const UNAVAILABLE = "Los mapas de sismos no están disponibles por ahora.";

/** IGP's event number from a route parameter; anything else is a missing page. */
export function quakeNumber(param: string): number {
  if (!/^\d{1,9}$/u.test(param)) error(404, "Sismo no encontrado");
  return Number(param);
}

function refuse(status: number): never {
  if (status === 503) error(503, UNAVAILABLE);
  if (status === 404) error(404, "Sismo no encontrado");
  error(502, UNAVAILABLE);
}

/** Every mapped earthquake, newest first. */
export async function listQuakes(fetch: typeof globalThis.fetch): Promise<Quake[]> {
  const { data, response } = await computeClient(fetch).GET("/api/v1/quakes");
  if (data === undefined) refuse(response.status);
  return data.quakes;
}

/** One quake, with the documents its map draws from (grid headers, stations). */
export async function getQuake(
  fetch: typeof globalThis.fetch,
  number: number,
): Promise<QuakeDetail> {
  const { data, response } = await computeClient(fetch).GET("/api/v1/quakes/{number}", {
    params: { path: { number } },
  });
  if (data === undefined) refuse(response.status);
  return data;
}
