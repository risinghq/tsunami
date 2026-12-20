import { z } from "zod";

import { calculationSchema, travelTimesSchema } from "./compute.js";
import { earthquakeInputSchema } from "./earthquake.js";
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

/**
 * The protocol a worker image speaks. Images built before custom points send none and would
 * drop a run's points without an error, so they only claim runs that have none.
 */
export const POINTS_PROTOCOL = 2;

/**
 * Whether a worker process takes runs that flood a coast, which last over an hour: none of
 * them, them too, or only them. Images built before floods send nothing and take none.
 */
const FLOOD_CLAIMS = ["none", "also", "only"] as const;

export type FloodClaims = (typeof FLOOD_CLAIMS)[number];

export const claimRequestSchema = z.object({
  host: z.string().trim().max(200).nullish(),
  protocol: z.int().min(1).default(1),
  // The commit the worker's image was built from; older images and source checkouts send none.
  revision: z.string().trim().max(64).nullish(),
  floods: z.enum(FLOOD_CLAIMS).default("none"),
});

/** What the check copy of a run found when a verifier ran it again. */
export const VERDICTS = ["match", "mismatch"] as const;

export type Verdict = (typeof VERDICTS)[number];

export const leaseHeldSchema = z.object({ lease_token: leaseToken });

export const progressReportSchema = z.object({
  lease_token: leaseToken,
  message: z.string().trim().min(1).max(200),
  step: z.string().max(64).nullish(),
  step_index: z.int().min(1).max(100).nullish(),
  total_steps: z.int().min(1).max(100).nullish(),
  // The share of the step done. Only a step that takes many minutes reports it.
  fraction: z.number().min(0).max(1).nullish(),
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
    input: earthquakeInputSchema,
    model: z.enum(MODELS),
  })
  .refine((job) => job.model === "forecast" || !job.input.mechanism, {
    message: "Only the forecast model takes a fault mechanism",
  });

export type ProgressReport = z.infer<typeof progressReportSchema>;
export type CompletionReport = z.infer<typeof completionReportSchema>;
export type FailureReport = z.infer<typeof failureReportSchema>;
