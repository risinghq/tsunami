import { and, desc, eq } from "drizzle-orm";

import type { EarthquakeInput } from "#lib/schema/earthquake.js";
import type { Model } from "#lib/schema/model.js";
import type { Visibility } from "#lib/schema/visibility.js";
import { db } from "#lib/server/db/index.js";
import { type Simulation, simulation } from "#lib/server/db/schema.js";
import { enqueue } from "#lib/server/jobs/runs.js";
import {
  type SimulationDetails,
  type SimulationWithJobs,
  toSimulationDetails,
} from "#lib/server/simulation-details.js";

/** One run with the small outputs its page renders; the list leaves them out. */
export type SimulationPage = SimulationDetails &
  Pick<Simulation, "documents"> & {
    /** The viewer owns the run, so the page offers its controls. */
    owned: boolean;
  };

/** How many public runs the gallery lists, newest first. */
export const GALLERY_SIZE = 60;

/** Queue a run for `userId` and return its id. */
export async function submitSimulation(
  userId: string,
  params: EarthquakeInput,
  model: Model,
  now: Date,
): Promise<string> {
  const id = crypto.randomUUID();
  await enqueue({ id, userId, params, model }, now);
  return id;
}

export async function listSimulations(userId: string, now: Date): Promise<SimulationDetails[]> {
  const rows = await db.query.simulation.findMany({
    where: eq(simulation.userId, userId),
    orderBy: desc(simulation.createdAt),
    with: { jobs: true },
  });
  return rows.map((row) => toSimulationDetails(row, now));
}

/** The completed runs their owners made public, newest first. */
export async function listPublicSimulations(now: Date): Promise<SimulationDetails[]> {
  const rows = await db.query.simulation.findMany({
    where: and(eq(simulation.visibility, "public"), eq(simulation.status, "completed")),
    orderBy: desc(simulation.finishedAt),
    limit: GALLERY_SIZE,
    with: { jobs: true },
  });
  return rows.map((row) => toSimulationDetails(row, now));
}

function isShared(row: SimulationWithJobs): boolean {
  return row.visibility !== "private" && row.status === "completed";
}

/**
 * Run `id` as `viewerId` may see it: their own run, or a completed run its owner shared. A null
 * viewer is signed out. Undefined when the viewer may not see it.
 */
export async function openSimulation(
  viewerId: string | null,
  id: string,
  now: Date,
): Promise<SimulationPage | undefined> {
  const row = await db.query.simulation.findFirst({
    where: eq(simulation.id, id),
    with: { jobs: true },
  });
  if (!row) return undefined;
  const owned = viewerId !== null && row.userId === viewerId;
  if (!owned && !isShared(row)) return undefined;
  return { ...toSimulationDetails(row, now), documents: row.documents, owned };
}

/** Set who may open `userId`'s completed run `id`. False when no such run is theirs. */
export async function shareSimulation(
  userId: string,
  id: string,
  visibility: Visibility,
): Promise<boolean> {
  const rows = await db
    .update(simulation)
    .set({ visibility })
    .where(
      and(eq(simulation.id, id), eq(simulation.userId, userId), eq(simulation.status, "completed")),
    )
    .returning({ id: simulation.id });
  return rows.length > 0;
}
