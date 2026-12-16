import { relations } from "drizzle-orm";
import { index, integer, sqliteTable, text } from "drizzle-orm/sqlite-core";

import type { EarthquakeInput } from "#lib/schema/earthquake.js";
import { MODELS } from "#lib/schema/model.js";
import type { Quake } from "#lib/schema/quake.js";

import { user } from "./auth.schema";

export const simulation = sqliteTable(
  "simulation",
  {
    id: text("id").primaryKey(),
    userId: text("user_id")
      .notNull()
      .references(() => user.id, { onDelete: "cascade" }),
    params: text("params", { mode: "json" }).$type<EarthquakeInput>().notNull(),
    // Rows from before the forecast model ran the DHN pipeline.
    model: text("model", { enum: MODELS }).notNull(),
    submissionError: text("submission_error"),
    createdAt: integer("created_at", { mode: "timestamp_ms" })
      .$defaultFn(() => new Date())
      .notNull(),
  },
  (table) => [index("simulation_user_created_at_idx").on(table.userId, table.createdAt)],
);

export const simulationRelations = relations(simulation, ({ one }) => ({
  user: one(user, {
    fields: [simulation.userId],
    references: [user.id],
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

export type Simulation = typeof simulation.$inferSelect;
export type NewSimulation = typeof simulation.$inferInsert;

export * from "./auth.schema";
