import type { QuakeForecast, QuakeForecastDetail } from "@tsdhn/api-client";

import type { EarthquakeInput } from "#lib/schema/earthquake.js";

import {
  calculationFor,
  type CannedFile,
  documentsFor,
  filesFor,
  travelTimesFor,
} from "./canned.js";

/** The automatic forecasts the preview lists: one done, one running, one failed. */

const HOUR_MS = 60 * 60 * 1000;

interface Event {
  event: string;
  place: string;
  lon: number;
  lat: number;
  depth: number;
  magnitude: number;
  hoursAgo: number;
  status: "completed" | "running" | "failed";
  mechanism: QuakeForecast["mechanism"];
}

const EVENTS: Event[] = [
  {
    event: "pv0000pr01",
    place: "frente a Pisco, Perú (vista previa)",
    lon: -76.6,
    lat: -13.9,
    depth: 30,
    magnitude: 8.1,
    hoursAgo: 5,
    status: "completed",
    mechanism: { strike: 318, dip: 18, rake: 63 },
  },
  {
    event: "pv0000pr02",
    place: "frente a Arica, Chile (vista previa)",
    lon: -71.4,
    lat: -19.6,
    depth: 25,
    magnitude: 7.6,
    hoursAgo: 0.2,
    status: "running",
    mechanism: null,
  },
  {
    event: "pv0000pr03",
    place: "costa de Ecuador (vista previa)",
    lon: -80.2,
    lat: -0.8,
    depth: 20,
    magnitude: 7.2,
    hoursAgo: 30,
    status: "failed",
    mechanism: null,
  },
];

export interface PreviewForecast {
  summary: QuakeForecast;
  documents: Record<string, unknown>;
  files: Record<string, CannedFile>;
}

function previewForecast(event: Event, now: number): PreviewForecast {
  const origin = new Date(now - event.hoursAgo * HOUR_MS).toISOString();
  const input: EarthquakeInput = {
    Mw: event.magnitude,
    h: event.depth,
    lat0: event.lat,
    lon0: event.lon,
    origin,
  };
  const done = event.status === "completed";
  const files = done ? filesFor("forecast", input) : {};
  return {
    summary: {
      event: event.event,
      origin,
      lon: event.lon,
      lat: event.lat,
      depth: event.depth,
      magnitude: event.magnitude,
      magnitude_type: "mww",
      place: event.place,
      fault: event.mechanism ? "usgs" : "table",
      mechanism: event.mechanism,
      simulation_id: `00000000-0000-5000-8000-${event.event.slice(-12).padStart(12, "0")}`,
      status: event.status,
      calculation: event.status === "failed" ? null : calculationFor(input),
      travel_times: done ? travelTimesFor(input) : null,
      files: Object.keys(files).sort(),
      error: event.status === "failed" ? "the solver diverged (preview failure)" : null,
      updated_at: new Date(now).toISOString(),
    },
    documents: done ? documentsFor("forecast", input) : {},
    files,
  };
}

export const FORECAST_FILES_PREFIX = "/_preview/forecast-files/";

const json = (body: unknown, status = 200) => Response.json(body, { status });

/** A forecast's summary, or a redirect to one of its files when `name` is given. */
function forecastRoute(
  forecasts: PreviewForecast[],
  event: string,
  name: string | undefined,
): Response {
  const found = forecasts.find((forecast) => forecast.summary.event === event);
  if (found === undefined) return json({ detail: `No forecast of event ${event}` }, 404);
  if (name === undefined) {
    const detail: QuakeForecastDetail = { ...found.summary, documents: found.documents };
    return json(detail);
  }
  if (!(name in found.files)) return json({ detail: "File not found" }, 404);
  const location = `${FORECAST_FILES_PREFIX}${event}/${encodeURIComponent(name)}`;
  return new Response(null, { status: 307, headers: { location } });
}

/** Answers a GET under `/api/v1/forecasts`, or `undefined` for any other path. */
function forecastApi(forecasts: () => PreviewForecast[], path: string): Response | undefined {
  if (path === "/api/v1/forecasts")
    return json({ forecasts: forecasts().map((forecast) => forecast.summary) });
  const match = /^\/api\/v1\/forecasts\/([a-z0-9]+)(?:\/files\/([^/]+))?$/u.exec(path);
  if (match === null) return undefined;
  const name = match[2] === undefined ? undefined : decodeURIComponent(match[2]);
  return forecastRoute(forecasts(), match[1], name);
}

/** Serves a file the forecast routes redirected to. */
function forecastFile(forecasts: PreviewForecast[], pathname: string): Response {
  const [event, name] = pathname.slice(FORECAST_FILES_PREFIX.length).split("/");
  const forecast = forecasts.find((candidate) => candidate.summary.event === event);
  const output = name === undefined ? undefined : forecast?.files[decodeURIComponent(name)];
  if (output === undefined) return json({ detail: "Not found" }, 404);
  return new Response(output.body, { headers: { "content-type": output.content_type } });
}

/** The preview's forecasts, newest first, with origins set back from `now`. */
export function previewForecasts(now = Date.now()): PreviewForecast[] {
  return EVENTS.map((event) => previewForecast(event, now)).toSorted((a, b) =>
    b.summary.origin.localeCompare(a.summary.origin),
  );
}

/** The compute stub's forecast routes. The forecasts are built on first use, as the quakes are. */
export function createForecastPreview() {
  let forecasts: PreviewForecast[] | undefined;
  const now = () => (forecasts ??= previewForecasts());
  return {
    api: (path: string) => forecastApi(now, path),
    file: (pathname: string) => forecastFile(now(), pathname),
  };
}
