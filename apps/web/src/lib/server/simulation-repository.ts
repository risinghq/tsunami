import { error } from "@sveltejs/kit";
import type { Job, TsdhnClient } from "@tsdhn/api-client";
import { and, desc, eq } from "drizzle-orm";
import type { PgDatabase, PgQueryResultHKT } from "drizzle-orm/pg-core";

import * as schema from "#lib/server/db/schema.js";
import { type NewSimulation, simulation } from "#lib/server/db/schema.js";
import type { ForecastDocuments } from "#lib/forecast.js";
import { type SimulationDetails, toSimulationDetails } from "#lib/server/simulation-details.js";

/** One simulation with the small outputs its page renders; the list leaves them out. */
export type SimulationPage = SimulationDetails & { documents: ForecastDocuments };

export type SimulationDatabase = PgDatabase<PgQueryResultHKT, typeof schema>;

export type SimulationRepository = ReturnType<typeof createSimulationRepository>;

const UUID = /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/iu;

const COMPUTE_UNAVAILABLE = "El servicio de cálculo no responde.";

async function jobsById(client: TsdhnClient, ids: string[]): Promise<Map<string, Job>> {
  const { data } = await client.POST("/api/v1/jobs/query", { body: { simulation_ids: ids } });
  if (data === undefined) error(502, COMPUTE_UNAVAILABLE);
  return new Map(data.jobs.map((job) => [job.simulation_id, job]));
}

/** The job with its documents, or undefined when its submission has not reached the service. */
async function findJob(client: TsdhnClient, id: string) {
  const { data, response } = await client.GET("/api/v1/jobs/{simulation_id}", {
    params: { path: { simulation_id: id } },
  });
  if (data === undefined && response.status !== 404) error(502, COMPUTE_UNAVAILABLE);
  return data;
}

/**
 * The simulations in the web database, joined with their jobs in the compute service. `compute`
 * is called only for a read that needs jobs.
 */
export function createSimulationRepository(
  database: SimulationDatabase,
  compute: () => TsdhnClient,
) {
  return {
    async createSimulation(data: NewSimulation): Promise<void> {
      await database.insert(simulation).values(data);
    },

    async clearSubmissionFailure(id: string): Promise<void> {
      await database.update(simulation).set({ submissionError: null }).where(eq(simulation.id, id));
    },

    async recordSubmissionFailure(id: string, message: string): Promise<void> {
      await database
        .update(simulation)
        .set({ submissionError: message })
        .where(eq(simulation.id, id));
    },

    async listSimulations(userId: string): Promise<SimulationDetails[]> {
      const rows = await database
        .select()
        .from(simulation)
        .where(eq(simulation.userId, userId))
        .orderBy(desc(simulation.createdAt));
      if (rows.length === 0) return [];

      const ids = rows.map((row) => row.id);
      const jobs = await jobsById(compute(), ids);
      return rows.map((row) => toSimulationDetails(row, jobs.get(row.id)));
    },

    async getSimulation(userId: string, id: string): Promise<SimulationPage | undefined> {
      // The id column is a UUID and Postgres rejects any other text with an error.
      if (!UUID.test(id)) return undefined;
      const rows = await database
        .select()
        .from(simulation)
        .where(and(eq(simulation.id, id), eq(simulation.userId, userId)))
        .limit(1);
      const row = rows.at(0);
      if (row === undefined) return undefined;

      const job = await findJob(compute(), row.id);
      return { ...toSimulationDetails(row, job), documents: job?.documents ?? {} };
    },
  };
}
