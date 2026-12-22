import { z } from "zod";

import { calculationSchema, travelTimesSchema } from "./compute.js";
import { type EarthquakeInput, earthquakeInputSchema } from "./earthquake.js";
import { MODELS } from "./model.js";

export const JOB_STATUSES = ["queued", "running", "completed", "failed"] as const;

export type JobStatus = (typeof JOB_STATUSES)[number];

/**
 * What happens to a job. `lapsed` is a lease that ran out with no word from its worker; `stopped`
 * is a job ended because another job of its run failed.
 */
export const JOB_EVENT_KINDS = [
  "claimed",
  "step",
  "completed",
  "released",
  "retried",
  "failed",
  "lapsed",
  "stopped",
] as const;

export type JobEventKind = (typeof JOB_EVENT_KINDS)[number];

/**
 * Request bodies of the worker protocol, as
 * packages/services/tsdhn_services/worker/site.py sends them.
 */
const leaseToken = z.uuid();
const outputName = z.string().regex(/^[a-z0-9_]{1,64}$/u);

export const enrollRequestSchema = z.object({
  code: z.string().min(1).max(200),
  name: z.string().trim().min(1).max(80),
});

/**
 * The oldest worker protocol the site serves. Raise it with `PROTOCOL` in
 * packages/services/tsdhn_services/worker/site.py when an older image can no longer run a job.
 */
export const MIN_PROTOCOL = 3;

/**
 * The jobs a run splits into. A `wave` job computes the source, the arrival times and the wave.
 * A `flood` job floods the coast the input names, which can take over an hour. A worker
 * process names the kinds it takes.
 */
export const JOB_KINDS = ["wave", "flood"] as const;

export type JobKind = (typeof JOB_KINDS)[number];

/** The jobs a run of this input splits into. */
export function kindsOf(input: Pick<EarthquakeInput, "flood">): JobKind[] {
  return input.flood ? ["wave", "flood"] : ["wave"];
}

/**
 * What a claim says about the image that sent it. Every protocol can be read this way, so an old
 * image is told to update instead of failing on a field it does not know.
 */
export const claimantSchema = z.object({
  host: z.string().trim().max(200).nullish(),
  protocol: z.int().min(1).default(1),
  // The commit the worker's image was built from; a source checkout sends none.
  revision: z.string().trim().max(64).nullish(),
});

export const claimRequestSchema = z.object({
  kinds: z.array(z.enum(JOB_KINDS)).min(1).max(JOB_KINDS.length),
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

/** A wave job reports the calculation and travel times; a flood job reports neither. */
export const completionReportSchema = z.object({
  lease_token: leaseToken,
  calculation: calculationSchema.nullish(),
  travel_times: travelTimesSchema.nullish(),
  outputs: z.array(outputName).min(1).max(32),
  documents: z.record(outputName, z.unknown()).default({}),
});

export const failureReportSchema = z.object({
  lease_token: leaseToken,
  error_type: z.string().regex(/^[A-Za-z_][A-Za-z0-9_.]{0,99}$/u),
  message: z.string().max(2000).default(""),
  // The worker counts characters and this counts UTF-16 units, so the bound is twice its limit.
  traceback: z.string().max(16_000).optional(),
  transient: z.boolean().default(false),
});

/**
 * A run a service queues, as packages/services/tsdhn_services/quakes/site.py submits it. The worker
 * checks the input again with EarthquakeInput from packages/tsdhn/tsdhn/domain.py when it claims the
 * run.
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
