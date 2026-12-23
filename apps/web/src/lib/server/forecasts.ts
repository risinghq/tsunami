import { error } from "@sveltejs/kit";
import { env } from "cloudflare:workers";
import { desc, eq } from "drizzle-orm";

import { spanishPlace } from "#lib/place.js";
import { FORECAST_EVENT, type ForecastDetail, type ForecastSummary } from "#lib/schema/forecast.js";
import { db } from "#lib/server/db/index.js";
import { forecast, simulation } from "#lib/server/db/schema.js";
import { forecastKey, outputKey, outputSpec } from "#lib/server/jobs/output-specs.js";
import { runFile } from "#lib/server/run-files.js";

const NOT_FOUND = "Pronóstico no encontrado";

/** A forecast's event key from a route parameter; anything else is a missing page. */
export function forecastEvent(param: string): string {
  if (!FORECAST_EVENT.test(param)) error(404, NOT_FOUND);
  return param;
}

/** Every automatic forecast, newest earthquake first. */
export async function listForecasts(): Promise<ForecastSummary[]> {
  const rows = await db.select().from(forecast).orderBy(desc(forecast.origin));
  return rows.map((row) => inSpanish(row.summary));
}

/** The service stores the place as the USGS wrote it. */
const inSpanish = (summary: ForecastSummary): ForecastSummary => ({
  ...summary,
  place: spanishPlace(summary.place),
});

/**
 * The forecasts service writes the whole summary each time it learns more about the event. The
 * first summary that reports a run completed copies the run's objects, so they outlive its
 * retention.
 */
export async function putForecast(summary: ForecastSummary): Promise<void> {
  const stored = await db.query.forecast.findFirst({ where: eq(forecast.event, summary.event) });
  if (summary.status === "completed" && !sameCompletedRun(stored?.summary, summary)) {
    await copyRunObjects(summary);
  }
  const row = { event: summary.event, origin: summary.origin, summary };
  await db
    .insert(forecast)
    .values(row)
    .onConflictDoUpdate({ target: forecast.event, set: { origin: row.origin, summary } });
}

function sameCompletedRun(stored: ForecastSummary | undefined, summary: ForecastSummary): boolean {
  return stored?.status === "completed" && stored.simulation_id === summary.simulation_id;
}

/** Buffered: R2 needs a known length, and a forecast's gzipped objects total a few megabytes. */
async function copyRunObjects(summary: ForecastSummary): Promise<void> {
  const copies = summary.files.map(async (name) => {
    const spec = outputSpec(name);
    if (spec?.storage !== "object") return;
    const source = await env.FILES.get(outputKey(summary.simulation_id, spec));
    if (source === null) return;
    await env.FILES.put(forecastKey(summary.event, name), await source.arrayBuffer(), {
      httpMetadata: source.httpMetadata,
    });
  });
  await Promise.all(copies);
}

async function findForecast(event: string): Promise<ForecastSummary> {
  const row = await db.query.forecast.findFirst({ where: eq(forecast.event, event) });
  if (row === undefined) error(404, NOT_FOUND);
  return inSpanish(row.summary);
}

async function forecastRun(summary: ForecastSummary) {
  const row = await db.query.simulation.findFirst({
    where: eq(simulation.id, summary.simulation_id),
    columns: { documents: true, calculation: true, travelTimes: true },
  });
  return row ?? { documents: {}, calculation: null, travelTimes: null };
}

export async function getForecast(event: string): Promise<ForecastDetail> {
  const summary = await findForecast(event);
  const { documents } = await forecastRun(summary);
  return { ...summary, documents };
}

/**
 * One file of a forecast. Its objects are the copies putForecast made, which outlive
 * the run's retention; a rerun of the event replaces them, so nothing here is immutable.
 */
export async function forecastFile(event: string, name: string): Promise<Response> {
  const summary = await findForecast(event);
  if (!summary.files.includes(name)) error(404, "Este archivo no está disponible.");
  return runFile(await forecastRun(summary), name, {
    key: () => forecastKey(event, name),
    filename: () => `${event}-${name}`,
    cacheControl: "no-cache",
  });
}
