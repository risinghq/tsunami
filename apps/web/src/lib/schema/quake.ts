import { z } from "zod";

/** A grid file of a quake map; the quakes service uploads these to R2. */
export const GRID_FILE = /^[a-z0-9.-]{1,64}\.u16$/u;

/** One IGP event as the quakes service summarises it. Depth is in metres. */
export const quakeSchema = z.object({
  number: z.int().min(0).max(999_999_999),
  origin: z.iso.datetime({ offset: true }),
  lon: z.number(),
  lat: z.number(),
  depth: z.number(),
  magnitude: z.number(),
  regime: z.string().nullish(),
  stations: z.int().min(0).default(0),
  records: z.int().min(0).default(0),
  largest_intensity: z.number().nullish(),
  largest_pga: z.number().nullish(),
  files: z
    .array(z.string().regex(/^[a-z0-9.-]{1,64}$/u))
    .max(64)
    .default([]),
  error: z.string().nullish(),
  mapped_at: z.iso.datetime({ offset: true }),
});

export type Quake = z.infer<typeof quakeSchema>;

/** What the quakes service publishes: the summary and every file but the grids. */
export const quakeDetailSchema = quakeSchema.extend({
  documents: z.record(z.string(), z.unknown()),
});

export type QuakeDetail = z.infer<typeof quakeDetailSchema>;
