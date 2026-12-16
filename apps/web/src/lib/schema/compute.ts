import type { Calculation, TravelTimes } from "@tsdhn/api-client";
import { z } from "zod";

export const calculationSchema = z.object({
  length: z.number(),
  width: z.number(),
  dislocation: z.number(),
  seismic_moment: z.number(),
  tsunami_warning: z.string(),
  distance_to_coast: z.number(),
  azimuth: z.number(),
  dip: z.number(),
  epicenter_location: z.string(),
  rectangle_parameters: z.record(z.string(), z.number()),
  rectangle_corners: z.array(z.record(z.string(), z.number())),
}) satisfies z.ZodType<Calculation>;

export const travelTimesSchema = z.object({
  arrival_times: z.record(z.string(), z.iso.datetime({ offset: true })),
  distances: z.record(z.string(), z.number()),
}) satisfies z.ZodType<TravelTimes>;

export type { Calculation, TravelTimes };

export const previewSchema = z.object({
  calculation: calculationSchema,
  travel_times: travelTimesSchema,
});

/** What the estimate tells about an earthquake before a simulation runs. */
export type Preview = z.infer<typeof previewSchema>;
