import { hashPassword } from "better-auth/crypto";
import { env } from "cloudflare:workers";

import { GRID_FILE } from "#lib/schema/quake.js";
import { db } from "#lib/server/db/index.js";
import {
  account,
  forecast,
  job,
  jobEvent,
  simulation,
  user,
  worker,
} from "#lib/server/db/schema.js";
import { putQuake, quakeKey } from "#lib/server/quakes.js";

import { type CannedFile, DEMO_USER } from "./canned.js";
import { previewForecasts } from "./forecast-events.js";
import { historyFor, previewWorker } from "./job-history.js";
import { previewQuakes } from "./quake-files.js";
import { seededSimulations } from "./seeded.js";

const MIGRATIONS = import.meta.glob<string>("/drizzle/*.sql", {
  query: "?raw",
  import: "default",
  eager: true,
});

/**
 * Creates the tables, the demo user's runs and the forecasts in the preview's in-memory D1, and
 * their files in R2. The database outlives a Vite reload of this module, so one that already has
 * tables is left alone.
 */
export async function preparePreview(now: number): Promise<void> {
  const existing = await env.DB.prepare(
    "select 1 from sqlite_master where type = 'table' and name = 'user'",
  ).first();
  if (existing !== null) return;

  const statements = Object.keys(MIGRATIONS)
    .toSorted()
    .flatMap((path) => MIGRATIONS[path].split("--> statement-breakpoint"));
  await env.DB.batch(statements.map((statement) => env.DB.prepare(statement)));

  const forecasts = previewForecasts(now);
  const runs = [...seededSimulations(now), ...forecasts.map((preview) => preview.run)];
  await db.batch([
    db.insert(user).values({
      id: DEMO_USER.id,
      name: DEMO_USER.name,
      email: DEMO_USER.email,
      emailVerified: true,
    }),
    db.insert(account).values({
      id: `${DEMO_USER.id}-credential`,
      accountId: DEMO_USER.id,
      providerId: "credential",
      userId: DEMO_USER.id,
      password: await hashPassword(DEMO_USER.password),
    }),
    db.insert(worker).values(previewWorker(now)),
    // One row a statement: a run has 23 columns and D1 binds at most 100 parameters.
    ...runs.flatMap((run) => [
      db.insert(simulation).values(run.row),
      ...run.jobs.flatMap((row) => [
        db.insert(job).values(row),
        ...historyFor(row, run.row.model, now).map((event) => db.insert(jobEvent).values(event)),
      ]),
    ]),
    ...forecasts.map(({ summary }) =>
      db.insert(forecast).values({ event: summary.event, origin: summary.origin, summary }),
    ),
  ]);
  const objects = [...runs.flatMap((run) => run.objects), ...forecasts.flatMap((f) => f.copies)];
  await Promise.all(
    objects.map(({ key, file }) =>
      env.FILES.put(key, file.body, { httpMetadata: { contentType: file.content_type } }),
    ),
  );
  await seedPreviewQuakes(now);
}

/** Publishes the canned quakes as the quakes service would: grids to R2, the rest to D1. */
export async function seedPreviewQuakes(now: number): Promise<void> {
  const quakes = previewQuakes(now);
  const grids = quakes.flatMap(({ summary, files }) =>
    Object.entries(files)
      .filter(([name]) => GRID_FILE.test(name))
      .map(([name, file]) => env.FILES.put(quakeKey(summary.number, name), file.body)),
  );
  await Promise.all(grids);
  await Promise.all(
    quakes.map(({ summary, files }) => putQuake({ ...summary, documents: documentsOf(files) })),
  );
}

function documentsOf(files: Record<string, CannedFile>): Record<string, unknown> {
  const decoder = new TextDecoder();
  const documents = Object.entries(files)
    .filter(([name]) => !GRID_FILE.test(name))
    .map(([name, { body }]): [string, unknown] => [
      name,
      JSON.parse(typeof body === "string" ? body : decoder.decode(body)),
    ]);
  return Object.fromEntries(documents);
}
