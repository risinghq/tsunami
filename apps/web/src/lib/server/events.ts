import { error } from "@sveltejs/kit";
import { and, eq, gte, lte } from "drizzle-orm";

import { type EventSummary, isQuakeId, joinEvents } from "#lib/events.js";
import type { TravelTimes } from "#lib/schema/compute.js";
import { FORECAST_EVENT, type ForecastDetail } from "#lib/schema/forecast.js";
import type { QuakeDetail } from "#lib/schema/quake.js";
import { db } from "#lib/server/db/index.js";
import { forecast, quake } from "#lib/server/db/schema.js";
import { arrivals } from "#lib/server/estimate/index.js";
import { getForecast, listForecasts } from "#lib/server/forecasts.js";
import { getQuake, listQuakes } from "#lib/server/quakes.js";

const NOT_FOUND = "Sismo no encontrado";

/**
 * Wide enough that two origin strings in different ISO forms (`Z`, `+00:00`, milliseconds) still
 * fall inside it; joinEvents applies the real window.
 */
const NEAR_MS = 60 * 60 * 1000;

export interface EventDetail {
  id: string;
  quake: QuakeDetail | null;
  forecast: ForecastDetail | null;
  /** The quick estimate of first-wave arrivals, for an event under the sea with no forecast. */
  estimate: TravelTimes | null;
}

/** Every earthquake with a shaking map or a forecast, newest first. */
export async function listEvents(): Promise<EventSummary[]> {
  const [quakes, forecasts] = await Promise.all([listQuakes(), listForecasts()]);
  return joinEvents(quakes, forecasts);
}

/** One event by IGP number or USGS id, with every record the site holds for it. */
export async function getEvent(id: string): Promise<EventDetail> {
  const origin = await originOf(id);
  const event = (await eventsNear(origin)).find((e) => e.id === id || e.forecast?.event === id);
  if (event === undefined) error(404, NOT_FOUND);
  const [quakeDetail, forecastDetail] = await Promise.all([
    event.quake ? getQuake(event.quake.number) : null,
    event.forecast ? getForecast(event.forecast.event) : null,
  ]);
  const estimate = forecastDetail === null && quakeDetail ? await arrivals(quakeDetail) : null;
  return { id: event.id, quake: quakeDetail, forecast: forecastDetail, estimate };
}

async function originOf(id: string): Promise<string> {
  let row: { origin: string } | undefined;
  if (isQuakeId(id)) {
    row = await db.query.quake.findFirst({
      where: eq(quake.number, Number(id)),
      columns: { origin: true },
    });
  } else if (FORECAST_EVENT.test(id)) {
    row = await db.query.forecast.findFirst({
      where: eq(forecast.event, id),
      columns: { origin: true },
    });
  }
  if (row === undefined) error(404, NOT_FOUND);
  return row.origin;
}

async function eventsNear(origin: string): Promise<EventSummary[]> {
  const at = Date.parse(origin);
  const from = new Date(at - NEAR_MS).toISOString();
  const to = new Date(at + NEAR_MS).toISOString();
  const [quakes, forecasts] = await Promise.all([
    db
      .select({ summary: quake.summary })
      .from(quake)
      .where(and(gte(quake.origin, from), lte(quake.origin, to))),
    db
      .select({ summary: forecast.summary })
      .from(forecast)
      .where(and(gte(forecast.origin, from), lte(forecast.origin, to))),
  ]);
  return joinEvents(
    quakes.map((row) => row.summary),
    forecasts.map((row) => row.summary),
  );
}
