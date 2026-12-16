import { hashPassword } from "better-auth/crypto";
import { env } from "cloudflare:workers";

import { GRID_FILE } from "#lib/schema/quake.js";
import { db } from "#lib/server/db/index.js";
import { account, simulation, user } from "#lib/server/db/schema.js";
import { putQuake, quakeKey } from "#lib/server/quakes.js";

import { type CannedFile, DEMO_USER } from "./canned.js";
import { previewQuakes } from "./quake-files.js";
import { seededSimulations } from "./seeded.js";

const MIGRATIONS = import.meta.glob<string>("/drizzle/*.sql", {
  query: "?raw",
  import: "default",
  eager: true,
});

/**
 * Creates the tables and the demo user's rows in the preview's in-memory D1.
 * The database outlives a Vite reload of this module, so one that already has
 * tables is left alone.
 */
export async function preparePreviewDatabase(now: number): Promise<void> {
  const existing = await env.DB.prepare(
    "select 1 from sqlite_master where type = 'table' and name = 'user'",
  ).first();
  if (existing !== null) return;

  const statements = Object.keys(MIGRATIONS)
    .toSorted()
    .flatMap((path) => MIGRATIONS[path].split("--> statement-breakpoint"));
  await env.DB.batch(statements.map((statement) => env.DB.prepare(statement)));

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
    db.insert(simulation).values(seededSimulations(now)),
  ]);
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
