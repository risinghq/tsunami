import { and, desc, eq } from "drizzle-orm";

import type { EarthquakeInput } from "#lib/schema/earthquake.js";
import type { Model } from "#lib/schema/model.js";
import { db } from "#lib/server/db/index.js";
import { type Simulation, simulation } from "#lib/server/db/schema.js";
import { enqueue } from "#lib/server/jobs/runs.js";
import { type SimulationDetails, toSimulationDetails } from "#lib/server/simulation-details.js";

/** One run with the small outputs its page renders; the list leaves them out. */
export type SimulationPage = SimulationDetails & Pick<Simulation, "documents">;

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

/** `userId`'s run `id`, or undefined when it is not theirs. */
export async function getSimulation(
  userId: string,
  id: string,
  now: Date,
): Promise<SimulationPage | undefined> {
  const row = await db.query.simulation.findFirst({
    where: and(eq(simulation.id, id), eq(simulation.userId, userId)),
    with: { jobs: true },
  });
  return row && { ...toSimulationDetails(row, now), documents: row.documents };
}
