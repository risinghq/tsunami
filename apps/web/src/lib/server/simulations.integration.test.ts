import { randomUUID } from "node:crypto";

import { type components, createTsdhnClient } from "@tsdhn/api-client";
import { drizzle } from "drizzle-orm/postgres-js";
import postgres from "postgres";
import { afterAll, beforeAll, beforeEach, describe, expect, it } from "vitest";

import * as schema from "./db/schema";
import { createSimulationRepository } from "./simulation-repository";

const databaseUrl = process.env.DATABASE_URL;
const INPUT = { Mw: 8.0, h: 25, lat0: -12.1, lon0: -77.2, origin: "2026-10-09T09:30:00Z" };

/** The jobs the compute service answers with, by simulation ID. */
const jobs = new Map<string, components["schemas"]["JobDetail"]>();
let computeIsDown = false;

async function compute(...args: Parameters<typeof fetch>): Promise<Response> {
  if (computeIsDown) return Response.json({ detail: "down" }, { status: 503 });
  const request = new Request(...args);
  const path = new URL(request.url).pathname;
  if (path === "/api/v1/jobs/query") {
    const { simulation_ids: ids } = (await request.json()) as { simulation_ids: string[] };
    return Response.json({ jobs: ids.flatMap((id) => jobs.get(id) ?? []) });
  }
  const job = jobs.get(path.slice("/api/v1/jobs/".length));
  return job ? Response.json(job) : Response.json({ detail: "Unknown job" }, { status: 404 });
}

describe("simulation repository", () => {
  let client: ReturnType<typeof postgres>;
  let repository: ReturnType<typeof createSimulationRepository>;

  beforeAll(() => {
    if (databaseUrl === undefined || databaseUrl === "") {
      throw new Error("DATABASE_URL is not set; run `mise run test:integration`");
    }
    client = postgres(databaseUrl, { max: 2 });
    repository = createSimulationRepository(drizzle(client, { schema }), () =>
      createTsdhnClient({
        baseUrl: "http://compute.test",
        computeApiToken: "token",
        fetch: compute,
      }),
    );
  });

  beforeEach(() => {
    jobs.clear();
    computeIsDown = false;
  });

  afterAll(async () => {
    await client.end();
  });

  it("keeps simulation reads scoped to the owning user", async () => {
    const ownerId = randomUUID();
    const otherUserId = randomUUID();
    const ownerSimulationId = randomUUID();
    const otherSimulationId = randomUUID();

    await client`
      INSERT INTO "user" ("id", "name", "email")
      VALUES (${ownerId}, 'Owner', ${`${ownerId}@example.test`}),
             (${otherUserId}, 'Other', ${`${otherUserId}@example.test`})
    `;

    await repository.createSimulation({
      id: ownerSimulationId,
      userId: ownerId,
      params: INPUT,
      model: "forecast",
    });
    await repository.createSimulation({
      id: otherSimulationId,
      userId: otherUserId,
      params: { ...INPUT, Mw: 7.5 },
      model: "forecast",
    });

    const ownerDetails = await repository.getSimulation(ownerId, ownerSimulationId);

    expect(ownerDetails).toMatchObject({
      id: ownerSimulationId,
      userId: ownerId,
      status: "submitting",
      outputs: [],
    });
    await expect(repository.getSimulation(otherUserId, ownerSimulationId)).resolves.toBeUndefined();
    await expect(repository.getSimulation(ownerId, otherSimulationId)).resolves.toBeUndefined();
    await expect(repository.listSimulations(ownerId)).resolves.toHaveLength(1);
  });

  it("shows each simulation with its own job, and fails when compute does not answer", async () => {
    const userId = randomUUID();
    const [running, unsubmitted] = [randomUUID(), randomUUID()];
    await client`
      INSERT INTO "user" ("id", "name", "email")
      VALUES (${userId}, 'Reader', ${`${userId}@example.test`})
    `;
    const row = { userId, params: INPUT, model: "forecast" } as const;
    await repository.createSimulation({ id: running, ...row });
    await repository.createSimulation({ id: unsubmitted, ...row });
    jobs.set(running, {
      simulation_id: running,
      status: "running",
      outputs: [],
      documents: { station_records: { stations: [] } },
    });

    const listed = await repository.listSimulations(userId);
    expect(new Map(listed.map(({ id, status }) => [id, status]))).toEqual(
      new Map([
        [running, "running"],
        [unsubmitted, "submitting"],
      ]),
    );
    await expect(repository.getSimulation(userId, running)).resolves.toMatchObject({
      status: "running",
      documents: { station_records: { stations: [] } },
    });

    computeIsDown = true;
    await expect(repository.listSimulations(userId)).rejects.toMatchObject({ status: 502 });
    await expect(repository.getSimulation(userId, running)).rejects.toMatchObject({ status: 502 });
  });

  it("finds nothing, instead of failing, for an id that is not a UUID", async () => {
    await expect(repository.getSimulation(randomUUID(), "garbage")).resolves.toBeUndefined();
    await expect(repository.getSimulation(randomUUID(), "")).resolves.toBeUndefined();
  });

  it("records and clears submission failures", async () => {
    const userId = randomUUID();
    const simulationId = randomUUID();

    await client`
      INSERT INTO "user" ("id", "name", "email")
      VALUES (${userId}, 'Submitter', ${`${userId}@example.test`})
    `;
    await repository.createSimulation({
      id: simulationId,
      userId,
      params: INPUT,
      model: "forecast",
    });

    await repository.recordSubmissionFailure(simulationId, "queue unavailable");
    await expect(repository.getSimulation(userId, simulationId)).resolves.toMatchObject({
      status: "submission_failed",
      submissionError: "queue unavailable",
    });

    await repository.clearSubmissionFailure(simulationId);
    await expect(repository.getSimulation(userId, simulationId)).resolves.toMatchObject({
      status: "submitting",
      submissionError: null,
    });
  });
});
