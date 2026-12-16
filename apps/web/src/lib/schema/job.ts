import { z } from "zod";

import { calculationSchema, travelTimesSchema } from "./compute.js";
import { mechanismSchema } from "./forecast.js";
import { MODELS } from "./model.js";

export const JOB_STATUSES = ["queued", "running", "completed", "failed"] as const;

export type JobStatus = (typeof JOB_STATUSES)[number];

/** Request bodies of the worker protocol, as packages/api/api/remote_worker.py sends them. */
const leaseToken = z.uuid();
const outputName = z.string().regex(/^[a-z0-9_]{1,64}$/u);

export const enrollRequestSchema = z.object({
  code: z.string().min(1).max(200),
  name: z.string().trim().min(1).max(80),
});

export const claimRequestSchema = z.object({
  host: z.string().trim().max(200).nullish(),
});

export const leaseHeldSchema = z.object({ lease_token: leaseToken });

export const progressReportSchema = z.object({
  lease_token: leaseToken,
  message: z.string().trim().min(1).max(200),
  step: z.string().max(64).nullish(),
  step_index: z.int().min(1).max(100).nullish(),
  total_steps: z.int().min(1).max(100).nullish(),
  calculation: calculationSchema.nullish(),
  travel_times: travelTimesSchema.nullish(),
});

export const uploadRequestSchema = z.object({
  lease_token: leaseToken,
  outputs: z.array(outputName).min(1).max(32),
});

export const completionReportSchema = z.object({
  lease_token: leaseToken,
  calculation: calculationSchema,
  travel_times: travelTimesSchema,
  outputs: z.array(outputName).min(1).max(32),
  documents: z.record(outputName, z.unknown()).default({}),
});

export const failureReportSchema = z.object({
  lease_token: leaseToken,
  error_type: z.string().regex(/^[A-Za-z_][A-Za-z0-9_.]{0,99}$/u),
  message: z.string().max(2000).default(""),
  transient: z.boolean().default(false),
});

/**
 * A run a service queues, as packages/api/api/compute_client.py submits it. The worker checks the
 * input again with packages/tsdhn/tsdhn/domain.py EarthquakeInput when it claims the run.
 */
export const serviceJobSchema = z
  .object({
    simulation_id: z.guid(),
    input: z.object({
      Mw: z.number(),
      h: z.number(),
      lat0: z.number(),
      lon0: z.number(),
      origin: z.iso.datetime({ offset: true }),
      mechanism: mechanismSchema.nullish(),
    }),
    model: z.enum(MODELS),
  })
  .refine((job) => job.model === "forecast" || !job.input.mechanism, {
    message: "Only the forecast model takes a fault mechanism",
  });

export type ProgressReport = z.infer<typeof progressReportSchema>;
export type CompletionReport = z.infer<typeof completionReportSchema>;
export type FailureReport = z.infer<typeof failureReportSchema>;
