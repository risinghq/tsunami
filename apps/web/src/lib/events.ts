import type { ForecastSummary } from "#lib/schema/forecast.js";
import type { Quake } from "#lib/schema/quake.js";

/**
 * IGP and USGS locate the same earthquake apart: origins differ by seconds and epicentres by tens
 * of kilometres. Two Peruvian quakes this close in both are rare enough to read as one.
 */
const SAME_EVENT_SECONDS = 90;
const SAME_EVENT_KM = 150;
const EARTH_RADIUS_KM = 6371;

interface Located {
  origin: string;
  lat: number;
  lon: number;
}

/** One earthquake as the site shows it: IGP's shaking map, a tsunami forecast, or both. */
export interface EventSummary {
  /** IGP's number when IGP mapped it, else the forecast's USGS id. */
  id: string;
  origin: string;
  lat: number;
  lon: number;
  magnitude: number;
  quake: Quake | null;
  forecast: ForecastSummary | null;
}

function distanceKm(a: Located, b: Located): number {
  const rad = Math.PI / 180;
  const dLat = (b.lat - a.lat) * rad;
  const dLon = (b.lon - a.lon) * rad;
  const h =
    Math.sin(dLat / 2) ** 2 +
    Math.cos(a.lat * rad) * Math.cos(b.lat * rad) * Math.sin(dLon / 2) ** 2;
  return 2 * EARTH_RADIUS_KM * Math.asin(Math.sqrt(h));
}

function secondsApart(a: Located, b: Located): number {
  return Math.abs(Date.parse(a.origin) - Date.parse(b.origin)) / 1000;
}

/** Whether two records locate the same earthquake. */
export function sameEvent(a: Located, b: Located): boolean {
  return secondsApart(a, b) <= SAME_EVENT_SECONDS && distanceKm(a, b) <= SAME_EVENT_KM;
}

/** Whether an event id names an IGP quake; a USGS id starts with its network's letters. */
export function isQuakeId(id: string): boolean {
  return /^\d{1,9}$/u.test(id);
}

/** Quakes and forecasts as events, newest first, each forecast joined to at most one quake. */
export function joinEvents(
  quakes: readonly Quake[],
  forecasts: readonly ForecastSummary[],
): EventSummary[] {
  // Pairs closest in time claim each other first.
  const pairs = forecasts
    .flatMap((forecast) =>
      quakes.filter((quake) => sameEvent(forecast, quake)).map((quake) => ({ forecast, quake })),
    )
    .toSorted((a, b) => secondsApart(a.forecast, a.quake) - secondsApart(b.forecast, b.quake));
  const partner = new Map<ForecastSummary | Quake, ForecastSummary | Quake>();
  for (const { forecast, quake } of pairs) {
    if (partner.has(forecast) || partner.has(quake)) continue;
    partner.set(forecast, quake).set(quake, forecast);
  }
  const events = [
    ...quakes.map((quake) =>
      quakeEvent(quake, (partner.get(quake) as ForecastSummary | undefined) ?? null),
    ),
    ...forecasts.filter((forecast) => !partner.has(forecast)).map(forecastEvent),
  ];
  return events.toSorted((a, b) => Date.parse(b.origin) - Date.parse(a.origin));
}

function quakeEvent(quake: Quake, forecast: ForecastSummary | null): EventSummary {
  const { origin, lat, lon, magnitude } = quake;
  return { id: String(quake.number), origin, lat, lon, magnitude, quake, forecast };
}

function forecastEvent(forecast: ForecastSummary): EventSummary {
  const { origin, lat, lon, magnitude } = forecast;
  return { id: forecast.event, origin, lat, lon, magnitude, quake: null, forecast };
}
