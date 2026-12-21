import { z } from "zod";

import { calculationSchema, travelTimesSchema } from "./compute.js";

/** A USGS event id, or `igp` and IGP's quake number. */
export const FORECAST_EVENT = /^[a-z0-9]{2,24}$/u;

/**
 * Why the quakes service queued a forecast: the catalogue that reported the earthquake, its
 * magnitude, its depth in kilometres, and the epicentre's distance to the sea in kilometres, 0
 * under the sea.
 */
const triggerSchema = z.object({
  source: z.enum(["usgs", "igp"]),
  magnitude: z.number(),
  depth: z.number(),
  sea: z.number().min(0),
});

export type Trigger = z.infer<typeof triggerSchema>;

/** A fault plane in degrees, as packages/tsdhn/tsdhn/domain.py Mechanism checks it. */
export const mechanismSchema = z.object({
  strike: z.number().min(0).max(360),
  dip: z.number().gt(0).max(90),
  rake: z.number().min(-180).max(180),
});

/**
 * The forecasts service's summary of one large earthquake near the sea, as
 * packages/services/tsdhn_services/quakes/schemas.py ForecastSummary writes it. Depth is in
 * kilometres. `fault` is `usgs` for the moment tensor in `mechanism`, `table` for the mecfoc
 * table's. `files` names the run's outputs once it completes. Forecasts queued before triggers were
 * recorded have none.
 */
export const forecastSummarySchema = z.object({
  event: z.string().regex(FORECAST_EVENT),
  origin: z.iso.datetime({ offset: true }),
  lon: z.number(),
  lat: z.number(),
  depth: z.number(),
  magnitude: z.number(),
  magnitude_type: z.string().max(16),
  place: z.string().max(200),
  fault: z.enum(["usgs", "table"]),
  mechanism: mechanismSchema.nullish(),
  simulation_id: z.guid(),
  status: z.string().max(32),
  calculation: calculationSchema.nullish(),
  travel_times: travelTimesSchema.nullish(),
  files: z
    .array(z.string().regex(/^[a-z0-9_]{1,64}$/u))
    .max(32)
    .default([]),
  error: z.string().max(4000).nullish(),
  trigger: triggerSchema.nullish(),
  updated_at: z.iso.datetime({ offset: true }),
});

export type ForecastSummary = z.infer<typeof forecastSummarySchema>;

/** One forecast with its run's small JSON outputs, by output name. */
export type ForecastDetail = ForecastSummary & { documents: Record<string, unknown> };
