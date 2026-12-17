import { isHttpError } from "@sveltejs/kit";
import { eq } from "drizzle-orm";
import { afterAll, describe, expect, it, vi } from "vitest";

import { openTestDatabase } from "../../../test/d1.ts";
import { simulation } from "#lib/server/db/schema.js";

import { load as loadEvent } from "../../routes/(data)/(map)/events/[id]/+page.server";
import { load as loadList } from "../../routes/(data)/events/+page.server";
import { GET as getFile } from "../../routes/files/forecasts/[event]/[name]/+server";
import { GET as listService } from "../../routes/api/forecasts/+server";
import { PUT as putForecast } from "../../routes/api/forecasts/[event]/+server";
import { POST as submit } from "../../routes/api/jobs/+server";
import { GET as jobState } from "../../routes/api/jobs/[id]/+server";
import { GET as jobOutputs } from "../../routes/api/jobs/[id]/outputs/+server";

const mocks = vi.hoisted(() => ({ env: {} as Record<string, unknown> }));
vi.mock("cloudflare:workers", () => ({ env: mocks.env }));
vi.mock("$app/env/private", () => ({ COMPUTE_API_TOKEN: "service-token" }));
// It reads the model's files through SvelteKit; quake-routes.test.ts covers the estimate.
vi.mock("#lib/server/estimate/index.js", () => ({ arrivals: () => null }));

const { db, env, close } = await openTestDatabase();
Object.assign(mocks.env, env);
afterAll(close);

const RUN = "7d3f1c2a-5b6e-4f70-8a91-b2c3d4e5f607";
const EVENT = "us6000uee5";
const INPUT = { Mw: 8.4, h: 25, lat0: -12.1, lon0: -77.2, origin: "2026-12-01T12:00:00Z" };
const PDF = new TextEncoder().encode("%PDF-1.7 mapa");

const service = (method: string, body?: unknown, token = "service-token") =>
  new Request("https://tsunami.test/api", {
    method,
    headers: { authorization: `Bearer ${token}`, "content-type": "application/json" },
    body: body === undefined ? undefined : JSON.stringify(body),
  });

/** A handler's status, whether it answers or throws. */
async function statusOf(call: () => Promise<Response> | Response): Promise<number> {
  try {
    return (await call()).status;
  } catch (caught) {
    if (isHttpError(caught)) return caught.status;
    throw caught;
  }
}

const summary = (event = EVENT) => ({
  event,
  origin: INPUT.origin,
  lon: INPUT.lon0,
  lat: INPUT.lat0,
  depth: INPUT.h,
  magnitude: INPUT.Mw,
  magnitude_type: "mww",
  place: "frente a Lima",
  fault: "table",
  simulation_id: RUN,
  status: "completed",
  files: ["input", "max_height_map"],
  updated_at: "2026-12-01T12:30:00Z",
});

const loadForecast = (id: string) => loadEvent({ params: { id }, locals: { user: null } } as never);
const file = (event: string, name: string) =>
  getFile({ params: { event, name }, locals: { user: null } } as never);

describe("the forecasts service publishes a forecast", () => {
  it("queues a run, copies its files and shows them to signed-out readers", async () => {
    const job = { simulation_id: RUN, input: INPUT, model: "forecast" };
    expect(await statusOf(() => submit({ request: service("POST", job, "guess") } as never))).toBe(
      401,
    );
    expect(
      await statusOf(() => submit({ request: service("POST", { input: INPUT }) } as never)),
    ).toBe(422);
    const queue = async () => {
      const queued = await submit({ request: service("POST", job) } as never);
      return [queued.status, await queued.json()];
    };
    const accepted = [201, { simulation_id: RUN, status: "queued" }];
    expect(await queue()).toEqual(accepted);
    expect(await queue(), "a resubmit answers the queued run").toEqual(accepted);
    const state = (id: string) => jobState({ params: { id }, request: service("GET") } as never);
    expect((await state(RUN)).status).toBe(200);
    expect(await statusOf(() => state("00000000-0000-4000-8000-000000000000"))).toBe(404);

    await db
      .update(simulation)
      .set({
        status: "completed",
        startedAt: new Date(),
        outputs: ["input", "max_height_map"],
        documents: { input: INPUT },
      })
      .where(eq(simulation.id, RUN));
    const outputs = await jobOutputs({ params: { id: RUN }, request: service("GET") } as never);
    expect(await outputs.json()).toHaveProperty("outputs", [
      { name: "input", filename: "input.json", content_type: "application/json" },
      { name: "max_height_map", filename: "maxola.pdf", content_type: "application/pdf" },
    ]);

    await env.FILES.put(`simulations/${RUN}/outputs/maxola.pdf`, PDF, {
      httpMetadata: { contentType: "application/pdf" },
    });
    const store = (body: unknown) =>
      putForecast({ params: { event: EVENT }, request: service("PUT", body) } as never);
    expect((await store(summary("us7000abcd"))).status).toBe(422);
    expect((await store(summary())).status).toBe(204);

    const listed = await listService({ request: service("GET") } as never);
    expect(await listed.json()).toEqual({ forecasts: [summary()] });
    const events = await loadList({ url: new URL("https://tsunami.test/events") } as never);
    expect(events).toMatchObject({ quakes: [{ id: EVENT, quake: null, forecast: summary() }] });
    expect(await loadForecast(EVENT)).toEqual({
      event: { id: EVENT, quake: null, forecast: { ...summary(), documents: { input: INPUT } } },
      estimate: null,
    });

    const map = await file(EVENT, "max_height_map");
    expect(Object.fromEntries(map.headers)).toMatchObject({
      "content-type": "application/pdf",
      "content-disposition": `attachment; filename="${EVENT}-max_height_map"`,
      "cache-control": "no-cache",
    });
    expect(new Uint8Array(await map.arrayBuffer())).toEqual(PDF);
    expect(await (await file(EVENT, "input")).json()).toEqual(INPUT);

    await env.FILES.delete(`simulations/${RUN}/outputs/maxola.pdf`);
    expect((await store(summary())).status, "a repeated summary copies nothing").toBe(204);
    const kept = await file(EVENT, "max_height_map");
    expect(new Uint8Array(await kept.arrayBuffer()), "the copy outlives the run").toEqual(PDF);
  });

  it.each([
    ["an id USGS would not issue", () => loadForecast("../index")],
    ["an event with no forecast", () => loadForecast("us0000none")],
    ["a file the forecast does not list", () => file(EVENT, "arrival_time_map")],
  ])("answers not found for %s", async (_, call) => {
    expect(await statusOf(call as () => Promise<Response>)).toBe(404);
  });
});
