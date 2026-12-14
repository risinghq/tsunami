import { isDeepStrictEqual } from "node:util";

import { and, eq, inArray } from "drizzle-orm";
import { z } from "zod";

import type { EarthquakeInput } from "#lib/schema/earthquake.js";
import { MODELS, type Model } from "#lib/schema/model.js";
import type { SimulationDatabase } from "#lib/server/simulation-repository.js";

import { previewOverview } from "./admin-overview.js";
import {
  calculationFor,
  documentsFor,
  filesFor,
  STEPS,
  storedOutputs,
  travelTimesFor,
} from "./canned.js";
import { computeJob, type ComputeJob, frameOf, statusOf } from "./compute-job.js";
import { jobInput } from "./job-input.js";
import { createForecastPreview } from "./forecast-events.js";
import { createQuakePreview } from "./quake-routes.js";
import { createRemoteWorkersPreview } from "./remote-workers.js";

export const COMPUTE_STUB_PREFIX = "/_preview/compute";
export const FILES_PREFIX = "/_preview/files/";

/** Source depth beyond which a submitted simulation fails, as a deep quake makes no tsunami. */
const DEEPEST_SOURCE_KM = 300;
/** A deep submission fails during this step. */
const FAILING_STEP = 3;

interface Options {
  db: SimulationDatabase;
  token: string;
  /** Pause between the stages of a submitted simulation. */
  stepMs?: number;
}

const inputSchema = z.object({
  Mw: z.number(),
  h: z.number(),
  lat0: z.number(),
  lon0: z.number(),
  origin: z.iso.datetime({ offset: true }),
}) satisfies z.ZodType<EarthquakeInput>;

const submissionSchema = z.object({
  simulation_id: z.string(),
  input: inputSchema,
  model: z.enum(MODELS).default("legacy"),
});

const querySchema = z.object({ simulation_ids: z.array(z.uuid()) });

const json = (body: unknown, status = 200) => Response.json(body, { status });

async function bodyOf(request: Request): Promise<unknown> {
  try {
    return await request.json();
  } catch {
    return null;
  }
}

const UNFINISHED = ["queued", "running"];
const FINISHED = new Set(["completed", "failed"]);

async function jobOf(db: SimulationDatabase, simulationId: string): Promise<ComputeJob | null> {
  const rows = await db.select().from(computeJob).where(eq(computeJob.simulationId, simulationId));
  return rows.at(0) ?? null;
}

async function inputOf(db: SimulationDatabase, simulationId: string) {
  const rows = await db.select().from(jobInput).where(eq(jobInput.simulationId, simulationId));
  return rows.at(0)?.input ?? null;
}

/** Write a stage only while the job is unfinished, so a finished job never changes again. */
async function update(
  db: SimulationDatabase,
  simulationId: string,
  values: Partial<ComputeJob>,
): Promise<void> {
  await db
    .update(computeJob)
    .set(values)
    .where(and(eq(computeJob.simulationId, simulationId), inArray(computeJob.status, UNFINISHED)));
}

/** The writes a job goes through, from start to its last status. */
function stagesOf(input: EarthquakeInput, model: Model): (() => Partial<ComputeJob>)[] {
  const calculation = calculationFor(input);
  const travelTimes = travelTimesFor(input);
  const tooDeep = input.h > DEEPEST_SOURCE_KM;
  const steps = tooDeep ? STEPS[model].slice(0, FAILING_STEP) : STEPS[model];
  const last = tooDeep
    ? () => ({
        status: "failed",
        error: `RuntimeError: the source at ${input.h} km is deeper than ${DEEPEST_SOURCE_KM} km and makes no tsunami (preview failure)`,
        finishedAt: new Date(),
      })
    : () => ({
        status: "completed",
        outputs: storedOutputs(model, input),
        documents: documentsFor(model, input),
        finishedAt: new Date(),
      });
  return [
    () => ({ status: "running", startedAt: new Date() }),
    ...steps.map((step, index) => () => ({
      step,
      stepIndex: index + 1,
      totalSteps: STEPS[model].length,
      calculation,
      travelTimes,
    })),
    last,
  ];
}

/** Stream frames until the job finishes. */
function events(db: SimulationDatabase, simulationId: string): Response {
  const encoder = new TextEncoder();
  let timer: ReturnType<typeof setInterval> | undefined;
  let closed = false;
  const stream = new ReadableStream<Uint8Array>({
    start(controller) {
      let last = "";
      let ticks = 0;
      const poll = async () => {
        const job = await jobOf(db, simulationId);
        if (closed || job === null) return;
        const data = JSON.stringify(frameOf(job));
        if (data !== last) {
          last = data;
          controller.enqueue(encoder.encode(`data: ${data}\n\n`));
        } else if (++ticks % 15 === 0) {
          controller.enqueue(encoder.encode(": keepalive\n\n"));
        }
        if (FINISHED.has(job.status)) {
          closed = true;
          clearInterval(timer);
          controller.close();
        }
      };
      timer = setInterval(() => void poll(), 1000);
      void poll();
    },
    cancel() {
      closed = true;
      clearInterval(timer);
    },
  });
  return new Response(stream, { headers: { "content-type": "text/event-stream" } });
}

async function calculate(request: Request): Promise<Response> {
  const input = inputSchema.safeParse(await bodyOf(request));
  if (!input.success) return json({ detail: "Mw, h, lat0 and lon0 are required" }, 422);
  return json({
    calculation: calculationFor(input.data),
    travel_times: travelTimesFor(input.data),
  });
}

/** Write each stage of a new job after its pause, as a worker would. */
function run(
  db: SimulationDatabase,
  stepMs: number,
  simulationId: string,
  input: EarthquakeInput,
  model: Model,
): void {
  stagesOf(input, model).forEach((stage, index) => {
    const timer = setTimeout(() => void update(db, simulationId, stage()), (index + 1) * stepMs);
    timer.unref();
  });
}

async function submit(db: SimulationDatabase, stepMs: number, request: Request): Promise<Response> {
  const parsed = submissionSchema.safeParse(await bodyOf(request));
  if (!parsed.success) return json({ detail: "simulation_id and input are required" }, 422);
  const { simulation_id: simulationId, input, model } = parsed.data;
  const created = await db.transaction(async (tx) => {
    const inserted = await tx
      .insert(computeJob)
      .values({ id: crypto.randomUUID(), simulationId, status: "queued" })
      .onConflictDoNothing()
      .returning({ id: computeJob.id });
    if (inserted.length > 0) await tx.insert(jobInput).values({ simulationId, input });
    return inserted.length > 0;
  });
  if (created) {
    run(db, stepMs, simulationId, input, model);
    return json({ simulation_id: simulationId, status: "queued" }, 201);
  }
  if (!isDeepStrictEqual(await inputOf(db, simulationId), input)) {
    return json({ detail: "Job id already exists with different input" }, 400);
  }
  return json({ simulation_id: simulationId, status: (await jobOf(db, simulationId))?.status });
}

async function query(db: SimulationDatabase, request: Request): Promise<Response> {
  const parsed = querySchema.safeParse(await bodyOf(request));
  if (!parsed.success) return json({ detail: "simulation_ids must be UUIDs" }, 422);
  const jobs = await db
    .select()
    .from(computeJob)
    .where(inArray(computeJob.simulationId, parsed.data.simulation_ids));
  return json({ jobs: jobs.map(statusOf) });
}

/** The job itself, its event stream, or a redirect to the output `name`. */
async function jobRoute(
  db: SimulationDatabase,
  simulationId: string,
  resource: string | undefined,
  name: string | undefined,
): Promise<Response> {
  const found = await jobOf(db, simulationId);
  if (found === null) return json({ detail: "Job not found" }, 404);
  if (resource === undefined) return json({ ...statusOf(found), documents: found.documents });
  if (name === undefined) return events(db, simulationId);
  if (found.outputs?.some((output) => output.name === name) !== true) {
    return json({ detail: "Output not found" }, 404);
  }
  const location = `${FILES_PREFIX}${simulationId}/${name}`;
  return new Response(null, { status: 307, headers: { location } });
}

/** A job's file, made again from its input, as the stub keeps no files. */
async function file(db: SimulationDatabase, pathname: string): Promise<Response> {
  const [simulationId, name] = pathname.slice(FILES_PREFIX.length).split("/");
  const found = await jobOf(db, simulationId).catch(() => null);
  const input = found === null ? null : await inputOf(db, simulationId);
  const names = (found?.outputs ?? []).map((output) => output.name);
  const output =
    input !== null && names.includes(name)
      ? filesFor(names.includes("station_records") ? "forecast" : "legacy", input)[name]
      : undefined;
  if (output === undefined) return json({ detail: "Not found" }, 404);
  return new Response(output.body, {
    headers: {
      "content-type": output.content_type,
      "content-disposition": `attachment; filename="${output.filename}"`,
    },
  });
}

/** Implements the compute API against the preview database. */
export function createComputeStub({ db, token, stepMs = 2500 }: Options) {
  const quakes = createQuakePreview();
  const forecasts = createForecastPreview();
  const remoteWorkers = createRemoteWorkersPreview();

  function handle(request: Request): Promise<Response> {
    if (request.headers.get("authorization") !== `Bearer ${token}`) {
      return Promise.resolve(json({ detail: "Invalid or missing token" }, 401));
    }
    const path = new URL(request.url).pathname.slice(COMPUTE_STUB_PREFIX.length);

    if (path === "/api/v1/calculations" && request.method === "POST") return calculate(request);
    if (path === "/api/v1/jobs" && request.method === "POST") return submit(db, stepMs, request);
    if (path === "/api/v1/jobs/query" && request.method === "POST") return query(db, request);

    const job = /^\/api\/v1\/jobs\/([^/]+)(?:\/(events|outputs\/([^/]+)))?$/u.exec(path);
    if (job !== null && request.method === "GET") return jobRoute(db, job[1], job[2], job[3]);

    if (request.method === "GET" && path === "/api/v1/admin/overview") {
      return previewOverview(db).then((overview) => json(overview));
    }
    const quake = request.method === "GET" ? quakes.api(path) : undefined;
    if (quake !== undefined) return Promise.resolve(quake);
    const forecast = request.method === "GET" ? forecasts.api(path) : undefined;
    if (forecast !== undefined) return Promise.resolve(forecast);
    return (
      remoteWorkers.route(path, request) ?? Promise.resolve(json({ detail: "Not found" }, 404))
    );
  }

  return {
    handle,
    file: (pathname: string) => file(db, pathname),
    quakeFile: quakes.file,
    forecastFile: forecasts.file,
  };
}
