import { error } from "@sveltejs/kit";
import type { QuakeForecast, QuakeForecastDetail } from "@tsdhn/api-client";

import { computeClient } from "#lib/server/compute-api.js";

export const UNAVAILABLE = "Los pronósticos no están disponibles por ahora.";

/** A USGS event id from a route parameter; anything else is a missing page. */
export function forecastEvent(param: string): string {
  if (!/^[a-z0-9]{2,24}$/u.test(param)) error(404, "Pronóstico no encontrado");
  return param;
}

function refuse(status: number): never {
  if (status === 503) error(503, UNAVAILABLE);
  if (status === 404) error(404, "Pronóstico no encontrado");
  error(502, UNAVAILABLE);
}

/** Every automatic forecast, newest earthquake first. */
export async function listForecasts(fetch: typeof globalThis.fetch): Promise<QuakeForecast[]> {
  const { data, response } = await computeClient(fetch).GET("/api/v1/forecasts");
  if (data === undefined) refuse(response.status);
  return data.forecasts;
}

export async function getForecast(
  fetch: typeof globalThis.fetch,
  event: string,
): Promise<QuakeForecastDetail> {
  const { data, response } = await computeClient(fetch).GET("/api/v1/forecasts/{event}", {
    params: { path: { event } },
  });
  if (data === undefined) refuse(response.status);
  return data;
}
