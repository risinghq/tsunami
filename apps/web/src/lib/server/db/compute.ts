import type { Calculation, TravelTimes } from "@tsdhn/api-client";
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
