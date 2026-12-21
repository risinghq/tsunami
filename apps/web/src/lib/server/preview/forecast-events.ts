import type { ForecastSummary } from "#lib/schema/forecast.js";
import { forecastKey } from "#lib/server/jobs/output-specs.js";

import { calculationFor, travelTimesFor } from "./canned.js";
import { type SeededObject, type SeededRun, seededRun, type SeededState } from "./seeded.js";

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
  job: SeededState;
  mechanism: ForecastSummary["mechanism"];
  /** The reporting catalogue and the distance to the sea in kilometres. */
  trigger: { source: "usgs" | "igp"; sea: number };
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
    job: { status: "completed", minutes: 4 },
    mechanism: { strike: 318, dip: 18, rake: 63 },
    trigger: { source: "usgs", sea: 0 },
  },
  {
    event: "pv0000pr02",
    place: "frente a Arica, Chile (vista previa)",
    lon: -71.4,
    lat: -19.6,
    depth: 25,
    magnitude: 7.6,
    hoursAgo: 0.2,
    job: { status: "running", stepIndex: 1 },
    mechanism: null,
    trigger: { source: "igp", sea: 0 },
  },
  {
    event: "pv0000pr03",
    place: "costa de Ecuador (vista previa)",
    lon: -80.2,
    lat: -0.8,
    depth: 20,
    magnitude: 7.2,
    hoursAgo: 30,
    job: { status: "failed", error: "Simulation failed at step 'forecast' (MemoryError)" },
    mechanism: null,
    trigger: { source: "usgs", sea: 18 },
  },
];

export interface PreviewForecast {
  summary: ForecastSummary;
  run: SeededRun;
  /** The forecasts service's copies of the run's R2 files, which outlive its retention. */
  copies: SeededObject[];
}

function previewForecast(event: Event, now: number): PreviewForecast {
  const origin = new Date(now - event.hoursAgo * HOUR_MS);
  const input = {
    Mw: event.magnitude,
    h: event.depth,
    lat0: event.lat,
    lon0: event.lon,
    origin: origin.toISOString(),
  };
  const id = `00000000-0000-5000-8000-${event.event.slice(-12).padStart(12, "0")}`;
  const run = seededRun({
    id,
    userId: null,
    input,
    model: "forecast",
    createdAt: new Date(origin.getTime() + 60_000),
    job: event.job,
  });
  const { job } = event;
  return {
    summary: {
      event: event.event,
      origin: input.origin,
      lon: event.lon,
      lat: event.lat,
      depth: event.depth,
      magnitude: event.magnitude,
      magnitude_type: "mww",
      place: event.place,
      fault: event.mechanism ? "usgs" : "table",
      mechanism: event.mechanism,
      simulation_id: id,
      status: job.status,
      calculation: job.status === "failed" ? null : calculationFor(input),
      travel_times: job.status === "completed" ? travelTimesFor(input) : null,
      files: (run.row.outputs ?? []).toSorted(),
      error: job.status === "failed" ? job.error : null,
      trigger: { ...event.trigger, magnitude: event.magnitude, depth: event.depth },
      updated_at: new Date(now).toISOString(),
    },
    run,
    copies: run.objects.map(({ name, file }) => ({
      name,
      key: forecastKey(event.event, name),
      file,
    })),
  };
}

/** The preview's forecasts, with origins set back from `now`. */
export function previewForecasts(now: number): PreviewForecast[] {
  return EVENTS.map((event) => previewForecast(event, now));
}
