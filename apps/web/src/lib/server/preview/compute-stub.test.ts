import type { Quake } from "@tsdhn/api-client";
import { eq } from "drizzle-orm";
import { beforeAll, describe, expect, it } from "vitest";
import { z } from "zod";

import { loadForecast } from "#lib/forecast.js";
import { valueAt } from "#lib/forecast-grid.js";
import { type JobFrame, parseFrame } from "#lib/job-stream.js";
import { layersOf, loadQuakeLayer, QUAKE_LAYERS } from "#lib/quakes.js";
import { previewSchema } from "#lib/schema/compute.js";
import { simulation } from "#lib/server/db/schema.js";
import type { SimulationDatabase } from "#lib/server/simulation-repository.js";

import {
  COMPUTE_STUB_PREFIX,
  createComputeStub,
  FILES_PREFIX,
  QUAKE_FILES_PREFIX,
} from "./compute-stub.js";
import { createPreviewDatabase } from "./database.js";

const TOKEN = "stub-token";
const COMPLETED = "00000000-0000-4000-8000-000000000001";

let db: SimulationDatabase;
let stub: ReturnType<typeof createComputeStub>;

beforeAll(async () => {
  db = await createPreviewDatabase();
  stub = createComputeStub({ db, token: TOKEN, stepMs: 2 });
});

function call(path: string, init: RequestInit = {}, token = TOKEN): Promise<Response> {
  return stub.handle(
    new Request(`http://stub.test${COMPUTE_STUB_PREFIX}${path}`, {
      ...init,
      headers: { authorization: `Bearer ${token}`, "content-type": "application/json" },
    }),
  );
}

const submit = (input: object) => {
  const simulation_id = crypto.randomUUID();
  return call("/api/v1/jobs", {
    method: "POST",
    body: JSON.stringify({ simulation_id, input }),
  }).then((response) => ({ response, simulation_id }));
};

/** Every frame of the progress stream, read until the stream closes. */
async function frames(simulationId: string): Promise<JobFrame[]> {
  const response = await call(`/api/v1/jobs/${simulationId}/events`);
  const text = await response.text();
  return text
    .split("\n\n")
    .filter((part) => part.startsWith("data: "))
    .map((part) => parseFrame(part.slice("data: ".length)))
    .filter((frame) => frame !== null);
}

const detailSchema = z.object({ detail: z.string() });
const statusSchema = z.object({ status: z.string() });

describe("compute stub", () => {
  it("rejects a request without the token", async () => {
    const response = await call("/api/v1/calculations", { method: "POST", body: "{}" }, "wrong");
    expect(response.status).toBe(401);
  });

  it("estimates a source from the magnitude", async () => {
    const small = await call("/api/v1/calculations", {
      method: "POST",
      body: JSON.stringify({
        Mw: 7.2,
        h: 20,
        lat0: -12,
        lon0: -78,
        origin: "2026-10-10T12:00:00Z",
      }),
    });
    const large = await call("/api/v1/calculations", {
      method: "POST",
      body: JSON.stringify({
        Mw: 8.8,
        h: 20,
        lat0: -12,
        lon0: -78,
        origin: "2026-10-10T12:00:00Z",
      }),
    });
    const [a, b] = (await Promise.all([small.json(), large.json()])).map((body) =>
      previewSchema.parse(body),
    );
    expect(b.calculation.length).toBeGreaterThan(a.calculation.length);
    expect(Object.keys(b.travel_times.arrival_times)).toContain("Callao");
  });

  it("queues a submitted simulation, then completes it with every output", async () => {
    const { response, simulation_id } = await submit({
      Mw: 8.2,
      h: 20,
      lat0: -15,
      lon0: -76,
      origin: "2026-10-10T12:30:00Z",
    });
    expect(response.status).toBe(201);
    expect(await response.json()).toEqual({ simulation_id, status: "queued" });

    const seen = await frames(simulation_id);
    expect(seen.at(-1)?.status).toBe("completed");
    expect(seen.at(-1)?.outputs).toContain("max_height_map");
  });

  it("runs a simulation once when the same ID is submitted again", async () => {
    const input = { Mw: 8.2, h: 20, lat0: -15, lon0: -76, origin: "2026-10-10T12:30:00Z" };
    const { simulation_id } = await submit(input);
    const again = await call("/api/v1/jobs", {
      method: "POST",
      body: JSON.stringify({ simulation_id, input }),
    });
    expect(again.status).toBe(200);

    const seen = await frames(simulation_id);
    expect(seen.at(-1)?.status).toBe("completed");
    const statuses = seen.map((frame) => frame.status);
    expect(statuses.indexOf("completed")).toBe(statuses.length - 1);
  });

  it("rejects a repeated ID with different input", async () => {
    const input = { Mw: 8.2, h: 20, lat0: -15, lon0: -76, origin: "2026-10-10T12:30:00Z" };
    const { simulation_id } = await submit(input);
    const again = await call("/api/v1/jobs", {
      method: "POST",
      body: JSON.stringify({ simulation_id, input: { ...input, Mw: 7.1 } }),
    });
    expect(again.status).toBe(400);
    expect(detailSchema.parse(await again.json()).detail).toMatch(/different input/u);
  });

  it("leaves a finished seeded simulation as it is when it is submitted again", async () => {
    const [{ params }] = await db
      .select({ params: simulation.params })
      .from(simulation)
      .where(eq(simulation.id, COMPLETED));
    const again = await call("/api/v1/jobs", {
      method: "POST",
      body: JSON.stringify({ simulation_id: COMPLETED, input: params }),
    });
    expect(again.status).toBe(200);
    expect(statusSchema.parse(await again.json()).status).toBe("completed");
    await new Promise((resolve) => {
      setTimeout(resolve, 60);
    });
    const seen = await frames(COMPLETED);
    expect(seen.map((frame) => frame.status)).toEqual(["completed"]);
  });

  it("fails a simulation whose source is too deep for a tsunami", async () => {
    const { simulation_id } = await submit({
      Mw: 8,
      h: 400,
      lat0: -15,
      lon0: -76,
      origin: "2026-10-10T12:30:00Z",
    });
    const seen = await frames(simulation_id);
    expect(seen.at(-1)?.status).toBe("failed");
  });

  it("streams one frame for a finished seeded simulation", async () => {
    const seen = await frames(COMPLETED);
    expect(seen.map((frame) => frame.status)).toEqual(["completed"]);
  });

  it("redirects an output to its canned file", async () => {
    const response = await call(`/api/v1/jobs/${COMPLETED}/outputs/max_height_map`);
    expect(response.status).toBe(307);
    const location = response.headers.get("location") ?? "";
    expect(location).toBe(`${FILES_PREFIX}${COMPLETED}/max_height_map`);

    const file = await stub.file(location);
    expect(file.headers.get("content-type")).toBe("application/pdf");
    expect((await file.text()).startsWith("%PDF-")).toBe(true);
  });

  it("completes a forecast submission with grids centred on its epicentre", async () => {
    const simulation_id = crypto.randomUUID();
    const input = { Mw: 8.6, h: 20, lat0: -13.4, lon0: -77.8, origin: "2026-10-10T12:30:00Z" };
    await call("/api/v1/jobs", {
      method: "POST",
      body: JSON.stringify({ simulation_id, input, model: "forecast" }),
    });
    const seen = await frames(simulation_id);
    expect(seen.at(-1)?.outputs).toContain("max_height_grid");
    expect(seen.at(-1)?.outputs).not.toContain("max_height_map");

    const follow = async (url: string) => {
      const path = new URL(url).pathname.slice(COMPUTE_STUB_PREFIX.length);
      const response = await call(path);
      return stub.file(response.headers.get("location") ?? "");
    };
    const forecast = await loadForecast(
      (url) => follow(url instanceof Request ? url.url : url.toString()),
      `http://stub.test${COMPUTE_STUB_PREFIX}/api/v1/jobs/${simulation_id}/outputs`,
      seen.at(-1)?.outputs?.includes("tides") ?? false,
    );
    const { header } = forecast.height;
    expect(header.west).toBeLessThan(input.lon0);
    expect(header.east).toBeGreaterThan(input.lon0);
    expect(valueAt(forecast.height, input.lon0, input.lat0)).toBeGreaterThan(1);
    expect(forecast.stations.stations.map((station) => station.name)).toContain("Callao");
    expect(forecast.tides?.origin).toBe(input.origin);
  });

  it("serves no file for an output the job does not have", async () => {
    const response = await stub.file(`${FILES_PREFIX}${COMPLETED}/max_height_grid`);
    expect(response.status).toBe(404);
  });

  it("answers 404 for an unknown job and an unknown output", async () => {
    expect((await call(`/api/v1/jobs/${crypto.randomUUID()}/events`)).status).toBe(404);
    expect((await call(`/api/v1/jobs/${COMPLETED}/outputs/nothing`)).status).toBe(404);
  });
});

describe("compute stub quakes", () => {
  const follow = async (url: RequestInfo | URL) => {
    const href = url instanceof Request ? url.url : url.toString();
    const response = await call(new URL(href).pathname.slice(COMPUTE_STUB_PREFIX.length));
    return stub.quakeFile(response.headers.get("location") ?? "");
  };

  it("lists quakes newest first, one of them unmapped", async () => {
    const { quakes } = (await (await call("/api/v1/quakes")).json()) as { quakes: Quake[] };
    const origins = quakes.map((quake) => Date.parse(quake.origin));
    expect(origins).toEqual([...origins].sort((a, b) => b - a));
    const unmapped = quakes.filter((quake) => quake.files.length === 0);
    expect(unmapped.map((quake) => typeof quake.error)).toEqual(["string"]);
    const mapped = quakes.filter((quake) => layersOf(quake.files).length === QUAKE_LAYERS.length);
    expect(mapped).toHaveLength(2);
  });

  it("serves every layer of a mapped quake, strongest at the epicentre", async () => {
    const quake = (await (await call("/api/v1/quakes/412")).json()) as Quake;
    const base = `http://stub.test${COMPUTE_STUB_PREFIX}/api/v1/quakes/412/files`;
    const layers = await Promise.all(
      layersOf(quake.files).map((layer) => loadQuakeLayer(follow, base, layer)),
    );
    for (const { grid, stations } of layers) {
      const centre = valueAt(grid, quake.lon, quake.lat) ?? 0;
      const corner = valueAt(grid, grid.header.west, grid.header.south) ?? 0;
      expect(centre).toBeGreaterThan(corner);
      expect(stations.length).toBeGreaterThan(0);
    }
    const [intensity] = layers;
    expect(intensity.grid.header.unit).toBe("MMI");
    const epicentre = valueAt(intensity.grid, quake.lon, quake.lat) ?? 0;
    expect(epicentre).toBeGreaterThanOrEqual(quake.largest_intensity ?? Infinity);
  });

  it("answers 404 for an unknown quake and an unknown file", async () => {
    expect((await call("/api/v1/quakes/1")).status).toBe(404);
    expect((await call("/api/v1/quakes/412/files/nothing.json")).status).toBe(404);
    expect(stub.quakeFile(`${QUAKE_FILES_PREFIX}398/pga.json`).status).toBe(404);
  });
});

describe("compute stub admin overview", () => {
  const overviewSchema = z.object({
    workers: z.array(
      z.object({ worker_id: z.string(), online: z.boolean(), jobs: z.array(z.unknown()) }),
    ),
    queue: z.object({ queued: z.number(), running: z.number() }),
    recent_jobs: z.array(
      z.object({ simulation_id: z.string(), status: z.string(), created_at: z.string() }),
    ),
  });

  it("reports the preview database's jobs, newest first, and one worker of each state", async () => {
    const response = await call("/api/v1/admin/overview");
    expect(response.status).toBe(200);
    const overview = overviewSchema.parse(await response.json());

    const jobs = overview.recent_jobs;
    expect(jobs.map((job) => job.simulation_id)).toContain(COMPLETED);
    const created = jobs.map((job) => job.created_at);
    expect(created).toEqual([...created].sort().reverse());
    expect(overview.queue.running).toBe(jobs.filter((job) => job.status === "running").length);
    expect(overview.workers.map((worker) => worker.online)).toEqual([true, false]);
    expect(overview.workers[0].jobs).toHaveLength(overview.queue.running);
  });
});

describe("compute stub remote workers", () => {
  const listSchema = z.object({
    workers: z.array(z.object({ worker_id: z.string(), revoked_at: z.string().nullish() })),
    open_enrollments: z.array(z.object({ institution: z.string() })),
  });
  const list = async () =>
    listSchema.parse(await (await call("/api/v1/admin/remote-workers")).json());

  it("lists a code until it expires and revokes a worker once", async () => {
    const issued = await call("/api/v1/admin/enrollments", {
      method: "POST",
      body: JSON.stringify({ institution: "IGP" }),
    });
    expect(issued.status).toBe(201);
    expect((await list()).open_enrollments.map((entry) => entry.institution)).toContain("IGP");

    const [worker] = (await list()).workers;
    const revoke = `/api/v1/admin/remote-workers/${worker.worker_id}/revoke`;
    expect((await call(revoke, { method: "POST" })).status).toBe(204);
    const revokedAt = (await list()).workers[0].revoked_at;
    expect(revokedAt).toEqual(expect.any(String));
    expect((await call(revoke, { method: "POST" })).status).toBe(204);
    expect((await list()).workers[0].revoked_at).toBe(revokedAt);

    const unknown = "/api/v1/admin/remote-workers/nobody/revoke";
    expect((await call(unknown, { method: "POST" })).status).toBe(404);
  });
});
