import type { TsdhnClient } from "@tsdhn/api-client";

import type { EarthquakeInput } from "#lib/schema/earthquake.js";
import type { Model } from "#lib/schema/model.js";
import type { SimulationRepository } from "#lib/server/simulation-repository.js";

type SubmissionRepository = Pick<
  SimulationRepository,
  "clearSubmissionFailure" | "recordSubmissionFailure"
>;

const UNSENT = "No se pudo enviar la simulación al servicio de cálculo.";

function errorMessage(error: unknown): string {
  return error instanceof Error && error.message !== "" ? error.message : UNSENT;
}

/** The API's `detail`, when its error body carries one. */
function refusalMessage(body: unknown): string {
  if (typeof body === "object" && body !== null && "detail" in body) {
    return typeof body.detail === "string" ? body.detail : JSON.stringify(body.detail);
  }
  return UNSENT;
}

type Submission = {
  id: string;
  params: EarthquakeInput;
  model: Model;
  submissionError?: string | null;
};

/** Why the API did not take the job, or null when it did. */
async function send(sim: Submission, client: TsdhnClient): Promise<string | null> {
  try {
    const { data, error } = await client.POST("/api/v1/jobs", {
      body: { simulation_id: sim.id, input: sim.params, model: sim.model },
    });
    return data === undefined ? refusalMessage(error) : null;
  } catch (error) {
    return errorMessage(error);
  }
}

export async function submitSimulation(
  sim: Submission,
  client: TsdhnClient,
  repository: SubmissionRepository,
): Promise<{ ok: true } | { ok: false; error: string }> {
  const failure = await send(sim, client);
  if (failure !== null) {
    await repository.recordSubmissionFailure(sim.id, failure);
    return { ok: false, error: failure };
  }
  if (typeof sim.submissionError === "string") await repository.clearSubmissionFailure(sim.id);
  return { ok: true };
}
