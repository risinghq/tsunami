import type { Calculation, Job, TravelTimes } from "@tsdhn/api-client";
import { integer, jsonb, pgSchema, text, timestamp, uuid } from "drizzle-orm/pg-core";

import type { ForecastDocuments } from "#lib/forecast.js";

const computeSchema = pgSchema("compute");

export type StoredOutput = {
  name: string;
  /** Absent for an output the job row keeps in `calculation`, `travel_times` or `documents`. */
  key?: string;
  filename: string;
  content_type: string;
};

export const computeJob = computeSchema.table("jobs", {
  id: uuid("id").primaryKey(),
  simulationId: uuid("simulation_id").notNull().unique(),
  status: text("status").notNull(),
  details: text("details"),
  step: text("step"),
  stepIndex: integer("step_index"),
  totalSteps: integer("total_steps"),
  calculation: jsonb("calculation").$type<Calculation>(),
  travelTimes: jsonb("travel_times").$type<TravelTimes>(),
  outputs: jsonb("outputs").$type<StoredOutput[]>(),
  documents: jsonb("documents").$type<ForecastDocuments>().notNull().default({}),
  error: text("error"),
  startedAt: timestamp("started_at", { withTimezone: true }),
  finishedAt: timestamp("finished_at", { withTimezone: true }),
  outputsExpiredAt: timestamp("outputs_expired_at", { withTimezone: true }),
});

export type ComputeJob = typeof computeJob.$inferSelect;

/** A job as one frame of its progress stream. */
export function frameOf(job: ComputeJob) {
  return {
    status: job.status,
    details: job.details,
    step: job.step,
    step_index: job.stepIndex,
    total_steps: job.totalSteps,
    calculation: job.calculation,
    travel_times: job.travelTimes,
    error: job.error,
    outputs: (job.outputs ?? []).map((output) => output.name),
  };
}

/** A job as the compute API's job endpoints answer it. */
export function statusOf(job: ComputeJob): Job {
  return {
    simulation_id: job.simulationId,
    ...frameOf(job),
    started_at: job.startedAt?.toISOString() ?? null,
    finished_at: job.finishedAt?.toISOString() ?? null,
    outputs_expired_at: job.outputsExpiredAt?.toISOString() ?? null,
  };
}
