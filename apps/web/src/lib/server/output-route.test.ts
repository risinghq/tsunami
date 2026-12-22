import { gzipSync } from "node:zlib";

import { isHttpError } from "@sveltejs/kit";
import { afterAll, describe, expect, it, vi } from "vitest";

import { openTestDatabase } from "../../../test/d1.ts";
import { simulation } from "#lib/server/db/schema.js";

import { GET } from "../../routes/(data)/(map)/simulations/[id]/outputs/[name]/+server";

const mocks = vi.hoisted(() => ({ env: {} as Record<string, unknown> }));
vi.mock("cloudflare:workers", () => ({ env: mocks.env }));

const { db, env, addUser, close } = await openTestDatabase();
Object.assign(mocks.env, env);
afterAll(close);

const DAY_MS = 86_400_000;
const CSV = gzipSync("puerto,llegada\nCallao,00:20\n");
const input = { Mw: 8.4, h: 25, lat0: -12.1, lon0: -77.2, origin: "2026-12-01T11:50:00Z" };
const calculation = { length: 400, tsunami_warning: "Genera un tsunami" };

await addUser("user-1");
await addUser("user-2");
const finished = (id: string, startedDaysAgo: number) => ({
  id,
  userId: "user-1",
  params: input,
  model: "forecast" as const,
  status: "completed" as const,
  outputs: ["input", "calculation", "travel_times_csv", "max_height_map"],
  documents: { input },
  calculation: calculation as never,
  startedAt: new Date(Date.now() - startedDaysAgo * DAY_MS),
});
await db
  .insert(simulation)
  .values([
    finished("sim-1", 1),
    finished("sim-old", 91),
    { ...finished("sim-unlisted", 1), visibility: "unlisted" },
  ]);
await env.FILES.put("simulations/sim-1/outputs/travel_times.csv", CSV, {
  httpMetadata: { contentType: "text/csv", contentEncoding: "gzip" },
});

const download = (id: string, name: string, user: string | null = "user-1") =>
  Promise.resolve().then(() =>
    GET({ params: { id, name }, locals: { user: user === null ? null : { id: user } } } as never),
  );

describe("downloading a run's output", () => {
  it.each([
    ["a signed-out reader", "sim-1", "travel_times_csv", null, 401],
    ["another account's run", "sim-1", "travel_times_csv", "user-2", 404],
    ["an output the run did not list", "sim-1", "arrival_time_map", "user-1", 404],
    ["a listed file missing from storage", "sim-1", "max_height_map", "user-1", 404],
    ["a run whose files the 90-day rule deleted", "sim-old", "input", "user-1", 410],
  ])("refuses %s", async (_, id, name, user, status) => {
    const caught = await download(id, name, user).catch((thrown: unknown) => thrown);
    expect(isHttpError(caught) && caught.status).toBe(status);
  });

  it("streams a stored file still gzipped, for the browser to unpack", async () => {
    const response = await download("sim-1", "travel_times_csv");

    expect(Object.fromEntries(response.headers)).toMatchObject({
      "content-type": "text/csv",
      "content-encoding": "gzip",
      "content-disposition": 'attachment; filename="travel_times.csv"',
      "cache-control": "private, max-age=3600, immutable",
    });
    expect(Buffer.from(await response.arrayBuffer())).toEqual(CSV);
  });

  it.each([
    ["a document", "sim-1", "input", "user-1", input],
    ["a result column", "sim-1", "calculation", "user-1", calculation],
    ["a document of a shared run, signed out", "sim-unlisted", "input", null, input],
  ])("answers %s from the run's row", async (_, id, name, user, expected) => {
    const response = await download(id, name, user);

    expect(response.headers.get("content-type")).toBe("application/json");
    expect(await response.json()).toEqual(expected);
  });
});
