import { isDeepStrictEqual } from "node:util";

import { z } from "zod";

import type { EarthquakeInput } from "#lib/schema/earthquake.js";
import { MODELS } from "#lib/schema/model.js";

import { previewOverview } from "./admin-overview.js";
import {
  calculationFor,
  documentsFor,
  filesFor,
  STEPS,
  storedOutputs,
  travelTimesFor,
} from "./canned.js";
import { type ComputeJob, frameOf, queuedJob, statusOf } from "./compute-job.js";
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
  token: string;
  /** The jobs the service starts with. */
  jobs?: ComputeJob[];
  /** Pause between the stages of a submitted simulation. */
  stepMs?: number;
}

type Jobs = Map<string, ComputeJob>;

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

const isFinished = (job: ComputeJob) => job.status === "completed" || job.status === "failed";

/** The changes a job goes through, from start to its last status. */
function stagesOf({ input, model }: ComputeJob): (() => Partial<ComputeJob>)[] {
  const calculation = calculationFor(input);
  const travelTimes = travelTimesFor(input);
  const tooDeep = input.h > DEEPEST_SOURCE_KM;
  const steps = tooDeep ? STEPS[model].slice(0, FAILING_STEP) : STEPS[model];
  const last = (): Partial<ComputeJob> =>
    tooDeep
      ? {
          status: "failed",
          error: `RuntimeError: the source at ${input.h} km is deeper than ${DEEPEST_SOURCE_KM} km and makes no tsunami (preview failure)`,
          finishedAt: new Date(),
        }
      : {
          status: "completed",
          outputs: storedOutputs(model, input),
          documents: documentsFor(model, input),
          finishedAt: new Date(),
        };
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
function events(job: ComputeJob): Response {
  const encoder = new TextEncoder();
  let timer: ReturnType<typeof setInterval> | undefined;
  const stream = new ReadableStream<Uint8Array>({
    start(controller) {
      let last = "";
      let ticks = 0;
      const poll = () => {
        const data = JSON.stringify(frameOf(job));
        if (data !== last) {
          last = data;
          controller.enqueue(encoder.encode(`data: ${data}\n\n`));
        } else if (++ticks % 15 === 0) {
          controller.enqueue(encoder.encode(": keepalive\n\n"));
        }
        if (isFinished(job)) {
          clearInterval(timer);
          controller.close();
        }
      };
      timer = setInterval(poll, 1000);
      poll();
    },
    cancel() {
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

/** Apply each stage of a new job after its pause, as a worker would. */
function run(job: ComputeJob, stepMs: number): void {
  stagesOf(job).forEach((stage, index) => {
    const apply = () => {
      Object.assign(job, stage());
    };
    setTimeout(apply, (index + 1) * stepMs).unref();
  });
}

async function submit(jobs: Jobs, stepMs: number, request: Request): Promise<Response> {
  const parsed = submissionSchema.safeParse(await bodyOf(request));
  if (!parsed.success) return json({ detail: "simulation_id and input are required" }, 422);
  const { simulation_id: simulationId, input, model } = parsed.data;
  const existing = jobs.get(simulationId);
  if (existing === undefined) {
    const job = queuedJob({ simulationId, input, model, createdAt: new Date() });
    jobs.set(simulationId, job);
    run(job, stepMs);
    return json({ simulation_id: simulationId, status: job.status }, 201);
  }
  if (!isDeepStrictEqual(existing.input, input)) {
    return json({ detail: "Job id already exists with different input" }, 400);
  }
  return json({ simulation_id: simulationId, status: existing.status });
}

async function query(jobs: Jobs, request: Request): Promise<Response> {
  const parsed = querySchema.safeParse(await bodyOf(request));
  if (!parsed.success) return json({ detail: "simulation_ids must be UUIDs" }, 422);
  const wanted = new Set(parsed.data.simulation_ids);
  return json({
    jobs: [...jobs.values()].filter((job) => wanted.has(job.simulationId)).map(statusOf),
  });
}

/** The job itself, its event stream, or a redirect to the output `name`. */
function jobRoute(
  job: ComputeJob | undefined,
  resource: string | undefined,
  name: string | undefined,
): Response {
  if (job === undefined) return json({ detail: "Job not found" }, 404);
  if (resource === undefined) return json({ ...statusOf(job), documents: job.documents });
  if (name === undefined) return events(job);
  if (!job.outputs.some((output) => output.name === name)) {
    return json({ detail: "Output not found" }, 404);
  }
  const location = `${FILES_PREFIX}${job.simulationId}/${name}`;
  return new Response(null, { status: 307, headers: { location } });
}

/** A job's file, made again from its input, as the stub keeps no files. */
function file(jobs: Jobs, pathname: string): Response {
  const [simulationId, name] = pathname.slice(FILES_PREFIX.length).split("/");
  const job = jobs.get(simulationId);
  if (job?.outputs.some((stored) => stored.name === name) !== true) {
    return json({ detail: "Not found" }, 404);
  }
  const output = filesFor(job.model, job.input)[name];
  return new Response(output.body, {
    headers: {
      "content-type": output.content_type,
      "content-disposition": `attachment; filename="${output.filename}"`,
    },
  });
}

/** Implements the compute API on jobs held in memory. */
export function createComputeStub({ token, jobs: initial = [], stepMs = 2500 }: Options) {
  const jobs: Jobs = new Map(initial.map((job) => [job.simulationId, job]));
  const quakes = createQuakePreview();
  const forecasts = createForecastPreview();
  const remoteWorkers = createRemoteWorkersPreview();

  function read(path: string): Response | undefined {
    const job = /^\/api\/v1\/jobs\/([^/]+)(?:\/(events|outputs\/([^/]+)))?$/u.exec(path);
    if (job !== null) return jobRoute(jobs.get(job[1]), job[2], job[3]);
    if (path === "/api/v1/admin/overview") return json(previewOverview(jobs.values()));
    return quakes.api(path) ?? forecasts.api(path);
  }

  async function handle(request: Request): Promise<Response> {
    if (request.headers.get("authorization") !== `Bearer ${token}`) {
      return json({ detail: "Invalid or missing token" }, 401);
    }
    const path = new URL(request.url).pathname.slice(COMPUTE_STUB_PREFIX.length);

    if (request.method === "POST") {
      if (path === "/api/v1/calculations") return calculate(request);
      if (path === "/api/v1/jobs") return submit(jobs, stepMs, request);
      if (path === "/api/v1/jobs/query") return query(jobs, request);
    }
    const answer = request.method === "GET" ? read(path) : undefined;
    return (
      answer ?? (await remoteWorkers.route(path, request)) ?? json({ detail: "Not found" }, 404)
    );
  }

  return {
    handle,
    file: (pathname: string) => file(jobs, pathname),
    quakeFile: quakes.file,
    forecastFile: forecasts.file,
  };
}
