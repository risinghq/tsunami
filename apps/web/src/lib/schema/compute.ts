import type { Calculation, components, TravelTimes } from "@tsdhn/api-client";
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
  arrival_times: z.record(z.string(), z.string()),
  distances: z.record(z.string(), z.number()),
  epicenter_info: z.record(z.string(), z.string()),
}) satisfies z.ZodType<TravelTimes>;

export const previewSchema = z.object({
  calculation: calculationSchema,
  travel_times: travelTimesSchema,
}) satisfies z.ZodType<components["schemas"]["CalculationPreview"]>;
