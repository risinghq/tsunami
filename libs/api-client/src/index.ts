import createClient, { type Client } from "openapi-fetch";
import type { components, paths } from "./generated/schema";

export type * from "./generated/schema";

export type Calculation = components["schemas"]["CalculationResponse"];
export type TravelTimes = components["schemas"]["TsunamiTravelResponse"];
export type Job = components["schemas"]["JobStatusResponse"];
export type Quake = components["schemas"]["QuakeSummary"];
export type QuakeDetail = components["schemas"]["QuakeDetail"];
export type QuakeForecast = components["schemas"]["ForecastSummary"];
export type QuakeForecastDetail = components["schemas"]["ForecastDetail"];

export interface TsdhnClientOptions {
  baseUrl: string;
  computeApiToken: string;
  fetch?: typeof globalThis.fetch;
}

/** Server-only client for authenticated compute API requests. */
export function createTsdhnClient(options: TsdhnClientOptions): Client<paths> {
  return createClient<paths>({
    baseUrl: options.baseUrl,
    fetch: options.fetch,
    headers: { Authorization: `Bearer ${options.computeApiToken}` },
  });
}

export type TsdhnClient = Client<paths>;
