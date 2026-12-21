import { eq } from "drizzle-orm";

import { forecastSummarySchema } from "#lib/schema/forecast.js";
import { serviceJobSchema } from "#lib/schema/job.js";
import { db } from "#lib/server/db/index.js";
import { simulation } from "#lib/server/db/schema.js";
import { listForecasts, putForecast } from "#lib/server/forecasts.js";
import { requireService } from "#lib/server/service-auth.js";
import { currentJob } from "#lib/simulation-status.js";

import { outputSpec, outputsExpiredAt } from "./output-specs.js";
import { enqueue } from "./runs.js";

/**
 * The routes packages/api/api/compute_client.py calls for the forecasts service. Errors carry
 * `detail`, which the client quotes when it raises.
 */

function refuse(status: number, detail: string): Response {
  return Response.json({ detail }, { status });
}

function findRun(id: string) {
  return db.query.simulation.findFirst({ where: eq(simulation.id, id), with: { jobs: true } });
}

/** Queue a forecast run under the caller's id, or answer the run queued before under it. */
export async function submitJob(request: Request, now: Date): Promise<Response> {
  await requireService(request);
  const parsed = serviceJobSchema.safeParse(await request.json().catch(() => undefined));
  if (!parsed.success) return refuse(422, parsed.error.message);
  const { simulation_id: id, input, model } = parsed.data;
  if (!(await findRun(id))) {
    // A second submission racing this one fails on the run's primary key and answers its run.
    await enqueue({ id, userId: null, params: input, model, checkOf: null }, now).catch(() => {});
  }
  const run = await findRun(id);
  if (!run) return refuse(500, "The run was not stored");
  return Response.json({ simulation_id: id, status: run.status }, { status: 201 });
}

export async function jobState(request: Request, id: string, now: Date): Promise<Response> {
  await requireService(request);
  const run = await findRun(id);
  if (!run) return refuse(404, "Job not found");
  const current = currentJob(run.jobs);
  return Response.json({
    simulation_id: run.id,
    status: run.status,
    step: current?.step ?? null,
    step_index: current?.stepIndex ?? null,
    total_steps: current?.totalSteps ?? null,
    calculation: run.calculation,
    travel_times: run.travelTimes,
    outputs: run.outputs,
    error: run.error,
    started_at: run.startedAt,
    finished_at: run.finishedAt,
    outputs_expired_at: outputsExpiredAt(run.startedAt, now),
  });
}

/** Each stored output's name, file name and type, for the forecasts service to copy. */
export async function jobOutputs(request: Request, id: string, now: Date): Promise<Response> {
  await requireService(request);
  const run = await findRun(id);
  if (!run) return refuse(404, "Job not found");
  if (outputsExpiredAt(run.startedAt, now)) return refuse(410, "The job's files were deleted");
  const outputs = run.outputs.flatMap((name) => {
    const spec = outputSpec(name);
    return spec ? [{ name, filename: spec.filename, content_type: spec.contentType }] : [];
  });
  return Response.json({ simulation_id: run.id, outputs });
}

export async function forecastSummaries(request: Request): Promise<Response> {
  await requireService(request);
  return Response.json({ forecasts: await listForecasts() });
}

export async function storeForecast(request: Request, event: string): Promise<Response> {
  await requireService(request);
  const parsed = forecastSummarySchema.safeParse(await request.json().catch(() => undefined));
  if (!parsed.success) return refuse(422, parsed.error.message);
  if (parsed.data.event !== event) return refuse(422, "The body's event does not match the path");
  await putForecast(parsed.data);
  return new Response(null, { status: 204 });
}
