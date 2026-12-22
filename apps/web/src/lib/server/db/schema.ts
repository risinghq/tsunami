import { relations } from "drizzle-orm";
import { index, integer, real, sqliteTable, text } from "drizzle-orm/sqlite-core";

import type { Calculation, TravelTimes } from "#lib/schema/compute.js";
import type { EarthquakeInput } from "#lib/schema/earthquake.js";
import type { ForecastSummary } from "#lib/schema/forecast.js";
import { JOB_EVENT_KINDS, JOB_KINDS, JOB_STATUSES, VERDICTS } from "#lib/schema/job.js";
import { MODELS } from "#lib/schema/model.js";
import type { Quake } from "#lib/schema/quake.js";
import { VISIBILITIES } from "#lib/schema/visibility.js";

import { user } from "./auth.schema";

/**
 * One run of a model and its merged result. A forecast run has no user. Its `job` rows do the
 * work; `status`, `details`, `error`, `startedAt` and `finishedAt` sum them up, and runs.ts
 * keeps them in step.
 */
export const simulation = sqliteTable(
  "simulation",
  {
    id: text("id").primaryKey(),
    userId: text("user_id").references(() => user.id, { onDelete: "cascade" }),
    params: text("params", { mode: "json" }).$type<EarthquakeInput>().notNull(),
    // Rows from before the forecast model ran the DHN pipeline.
    model: text("model", { enum: MODELS }).notNull(),
    status: text("status", { enum: JOB_STATUSES }).notNull().default("queued"),
    details: text("details"),
    calculation: text("calculation", { mode: "json" }).$type<Calculation>(),
    travelTimes: text("travel_times", { mode: "json" }).$type<TravelTimes>(),
    outputs: text("outputs", { mode: "json" }).$type<string[]>().notNull().default([]),
    documents: text("documents", { mode: "json" })
      .$type<Record<string, unknown>>()
      .notNull()
      .default({}),
    error: text("error"),
    createdAt: integer("created_at", { mode: "timestamp_ms" })
      .$defaultFn(() => new Date())
      .notNull(),
    startedAt: integer("started_at", { mode: "timestamp_ms" }),
    finishedAt: integer("finished_at", { mode: "timestamp_ms" }),
    // A check row runs run `checkOf` again on a verifier; no user owns it. verify.ts owns both.
    checkOf: text("check_of"),
    verdict: text("verdict", { enum: VERDICTS }),
    visibility: text("visibility", { enum: VISIBILITIES }).notNull().default("private"),
  },
  (table) => [
    index("simulation_user_created_at_idx").on(table.userId, table.createdAt),
    index("simulation_visibility_finished_at_idx").on(table.visibility, table.finishedAt),
  ],
);

/**
 * One piece of a run that one worker computes, from the queue to its result. A worker holds a
 * running row while `leaseToken` is set and `leaseExpiresAt` is ahead; runs.ts owns the states.
 * A row with no `availableAt` is never claimed.
 */
export const job = sqliteTable(
  "job",
  {
    id: text("id").primaryKey(),
    simulationId: text("simulation_id")
      .notNull()
      .references(() => simulation.id, { onDelete: "cascade" }),
    kind: text("kind", { enum: JOB_KINDS }).notNull(),
    status: text("status", { enum: JOB_STATUSES }).notNull().default("queued"),
    details: text("details"),
    step: text("step"),
    stepIndex: integer("step_index"),
    totalSteps: integer("total_steps"),
    // The share of the step done, for the steps that report it.
    stepFraction: real("step_fraction"),
    error: text("error"),
    attempt: integer("attempt").notNull().default(0),
    availableAt: integer("available_at", { mode: "timestamp_ms" }),
    leaseToken: text("lease_token"),
    leaseExpiresAt: integer("lease_expires_at", { mode: "timestamp_ms" }),
    workerId: text("worker_id"),
    createdAt: integer("created_at", { mode: "timestamp_ms" })
      .$defaultFn(() => new Date())
      .notNull(),
    startedAt: integer("started_at", { mode: "timestamp_ms" }),
    finishedAt: integer("finished_at", { mode: "timestamp_ms" }),
  },
  (table) => [
    index("job_status_available_at_idx").on(table.status, table.availableAt),
    index("job_simulation_id_idx").on(table.simulationId),
  ],
);

/**
 * One change of a job, as events.ts records it. `attempt`, `workerId` and `step` are the job's at
 * that moment, and `revision` is the one its worker ran.
 */
export const jobEvent = sqliteTable(
  "job_event",
  {
    id: integer("id").primaryKey({ autoIncrement: true }),
    jobId: text("job_id")
      .notNull()
      .references(() => job.id, { onDelete: "cascade" }),
    kind: text("kind", { enum: JOB_EVENT_KINDS }).notNull(),
    attempt: integer("attempt").notNull(),
    workerId: text("worker_id"),
    revision: text("revision"),
    step: text("step"),
    errorType: text("error_type"),
    message: text("message"),
    traceback: text("traceback"),
    createdAt: integer("created_at", { mode: "timestamp_ms" }).notNull(),
  },
  (table) => [index("job_event_job_id_idx").on(table.jobId)],
);

export const simulationRelations = relations(simulation, ({ one, many }) => ({
  user: one(user, {
    fields: [simulation.userId],
    references: [user.id],
  }),
  jobs: many(job),
}));

export const jobRelations = relations(job, ({ one }) => ({
  simulation: one(simulation, {
    fields: [job.simulationId],
    references: [simulation.id],
  }),
}));

/** Recovery mails asked for an address since `startedAt`; rate-limit.ts owns the rows. */
export const resetMail = sqliteTable("reset_mail", {
  email: text("email").primaryKey(),
  startedAt: integer("started_at", { mode: "timestamp_ms" }).notNull(),
  count: integer("count").notNull(),
});

/**
 * IGP events the quakes service mapped. The grids sit in R2 under
 * `quakes/{number}/`; every other file of the map is kept in `documents`.
 */
export const quake = sqliteTable(
  "quake",
  {
    number: integer("number").primaryKey({ autoIncrement: false }),
    origin: text("origin").notNull(),
    summary: text("summary", { mode: "json" }).$type<Quake>().notNull(),
    documents: text("documents", { mode: "json" }).$type<Record<string, unknown>>().notNull(),
  },
  (table) => [index("quake_origin_idx").on(table.origin)],
);

/**
 * A machine that runs simulations. It holds a bearer token; only its SHA-256 digest is kept.
 * It claims runs only once `approvedAt` is set. workers.ts owns the rows.
 */
export const worker = sqliteTable("worker", {
  id: text("id").primaryKey(),
  name: text("name").notNull(),
  institution: text("institution").notNull(),
  tokenHash: text("token_hash").notNull().unique(),
  createdAt: integer("created_at", { mode: "timestamp_ms" }).notNull(),
  revokedAt: integer("revoked_at", { mode: "timestamp_ms" }),
  lastSeenAt: integer("last_seen_at", { mode: "timestamp_ms" }),
  lastHost: text("last_host"),
  ownerId: text("owner_id").references(() => user.id, { onDelete: "set null" }),
  approvedAt: integer("approved_at", { mode: "timestamp_ms" }),
  // The commit its image was built from, as its last claim gave it.
  revision: text("revision"),
});

/**
 * A commit whose worker image the release workflow built and signed. A worker claims runs only
 * with a listed revision that an admin has not retired; releases.ts owns the rows.
 */
export const release = sqliteTable("release", {
  revision: text("revision").primaryKey(),
  digest: text("digest").notNull(),
  createdAt: integer("created_at", { mode: "timestamp_ms" }).notNull(),
  retiredAt: integer("retired_at", { mode: "timestamp_ms" }),
});

/**
 * A one-use code, good for one worker until `expiresAt`. An admin's code enrolls an approved
 * worker; any other account's code enrolls one that waits for an admin.
 */
export const enrollment = sqliteTable("enrollment", {
  id: text("id").primaryKey(),
  codeHash: text("code_hash").notNull().unique(),
  institution: text("institution").notNull(),
  createdAt: integer("created_at", { mode: "timestamp_ms" }).notNull(),
  expiresAt: integer("expires_at", { mode: "timestamp_ms" }).notNull(),
  workerId: text("worker_id"),
  createdBy: text("created_by").references(() => user.id, { onDelete: "cascade" }),
  approved: integer("approved", { mode: "boolean" }).notNull().default(false),
});

/** The forecasts service's summary of each USGS event it ran; the run is a simulation row. */
export const forecast = sqliteTable(
  "forecast",
  {
    event: text("event").primaryKey(),
    origin: text("origin").notNull(),
    summary: text("summary", { mode: "json" }).$type<ForecastSummary>().notNull(),
  },
  (table) => [index("forecast_origin_idx").on(table.origin)],
);

export type Simulation = typeof simulation.$inferSelect;
export type NewSimulation = typeof simulation.$inferInsert;
export type Job = typeof job.$inferSelect;
export type NewJob = typeof job.$inferInsert;

export * from "./auth.schema";
