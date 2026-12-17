import { type EventSummary, triggerReason } from "#lib/events.js";
import { formatCoordinates, formatMagnitude } from "#lib/format.js";
import { formatAcceleration, formatDepth, formatIntensity } from "#lib/quakes.js";
import type { ForecastSummary } from "#lib/schema/forecast.js";
import type { Quake } from "#lib/schema/quake.js";
import { type AtomEntry, atomResponse } from "#lib/server/atom.js";
import { listEvents } from "#lib/server/events.js";

import type { RequestHandler } from "./$types";

/** The newest events a reader's client fetches; older ones stay on the list page. */
const ENTRIES = 50;

// IGP's permission to republish covers derived values cited with a link to ACELDAT
// (docs/quakes.md, "Data use"). Feed readers often hide <rights>, so each entry cites it too.
const SOURCE =
  "Fuente: Red Acelerográfica Nacional del IGP (ACELDAT), https://www.igp.gob.pe/servicios/aceldat-peru/";
const RIGHTS = `${SOURCE}. Valores derivados por Tsunami, no son reportes oficiales del IGP.`;

const FORECAST_STATE: Record<string, string> = {
  queued: "pronóstico de tsunami en cola",
  running: "pronóstico de tsunami en curso",
  completed: "pronóstico de tsunami listo",
  failed: "el pronóstico de tsunami falló",
};

function shaking(quake: Quake): string[] {
  const parts = [
    `${formatDepth(quake.depth)} de profundidad`,
    `${quake.stations} ${quake.stations === 1 ? "estación" : "estaciones"}`,
  ];
  if ((quake.error ?? "") !== "") return [...parts, "sin mapa de sacudimiento"];
  if (typeof quake.largest_intensity === "number") {
    parts.push(`intensidad máxima ${formatIntensity(quake.largest_intensity)}`);
  }
  if (typeof quake.largest_pga === "number")
    parts.push(`PGA ${formatAcceleration(quake.largest_pga)}`);
  return parts;
}

function tsunami(forecast: ForecastSummary): string {
  const state = FORECAST_STATE[forecast.status] ?? "pronóstico de tsunami";
  return forecast.trigger ? `${state}: ${triggerReason(forecast.trigger)}` : state;
}

function summary({ quake, forecast }: EventSummary): string {
  const parts = quake
    ? shaking(quake)
    : [`${formatDepth((forecast?.depth ?? 0) * 1000)} de profundidad`];
  if (forecast) parts.push(tsunami(forecast));
  const text = `${parts.join(" · ")}.`;
  return quake ? `${text} ${SOURCE}` : text;
}

function entry(event: EventSummary, origin: string): AtomEntry {
  const link = `${origin}/events/${event.id}`;
  const where = event.quake
    ? formatCoordinates(event.lat, event.lon)
    : (event.forecast?.place ?? "");
  const updated = [event.quake?.mapped_at, event.forecast?.updated_at]
    .filter((at) => at !== undefined)
    .toSorted();
  return {
    id: link,
    title: `Sismo M ${formatMagnitude(event.magnitude)} · ${where}`,
    link,
    published: event.origin,
    updated: updated.at(-1) ?? event.origin,
    summary: summary(event),
  };
}

export const GET: RequestHandler = async ({ url }) => {
  const events = await listEvents();
  return atomResponse({
    title: "Sismos · Tsunami",
    subtitle: "Sismos con mapa de sacudimiento del IGP y pronóstico de tsunami automático.",
    self: `${url.origin}/events/feed.xml`,
    alternate: `${url.origin}/events`,
    rights: RIGHTS,
    entries: events.slice(0, ENTRIES).map((event) => entry(event, url.origin)),
  });
};
