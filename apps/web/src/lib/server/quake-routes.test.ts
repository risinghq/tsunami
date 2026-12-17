import { gzipSync } from "node:zlib";

import { isHttpError } from "@sveltejs/kit";
import { afterAll, beforeAll, describe, expect, it, vi } from "vitest";

import { openTestDatabase } from "../../../test/d1.ts";

const mocks = vi.hoisted(() => ({ env: {} as Record<string, unknown> }));
vi.mock("cloudflare:workers", () => ({ env: mocks.env }));
vi.mock("$app/env/private", () => ({ COMPUTE_API_TOKEN: "service-token" }));

import type { EventSummary } from "#lib/events.js";
import { valueAt } from "#lib/forecast-grid.js";
import { layersOf, loadQuakeLayer, QUAKE_LAYERS } from "#lib/quakes.js";
import type { Quake, QuakeDetail } from "#lib/schema/quake.js";

import { GET as listService } from "../../routes/api/quakes/+server";
import { PUT as putQuake } from "../../routes/api/quakes/[number]/+server";
import { PUT as putGrid } from "../../routes/api/quakes/[number]/files/[name]/+server";
import { load as loadEvent } from "../../routes/(data)/(map)/events/[id]/+page.server";
import { load as loadList } from "../../routes/(data)/events/+page.server";
import { GET as getFile } from "../../routes/files/quakes/[number]/[name]/+server";
import type { EventDetail } from "./events.js";
import { seedPreviewQuakes } from "./preview/database.js";

const { env, close } = await openTestDatabase();
afterAll(close);
beforeAll(async () => {
  Object.assign(mocks.env, env);
  await seedPreviewQuakes(Date.parse("2026-12-14T12:00:00Z"));
});

async function expectHttpError(action: unknown, status: number) {
  try {
    await action;
    throw new Error("expected handler to throw");
  } catch (caught) {
    expect(isHttpError(caught)).toBe(true);
    if (isHttpError(caught)) expect(caught.status).toBe(status);
  }
}

const list = (query = "") =>
  loadList({ url: new URL(`https://web.example/events${query}`) } as never);
const quake = async (id: string) => {
  const { event } = (await loadEvent({ params: { id } } as never)) as { event: EventDetail };
  return { quake: event.quake as QuakeDetail };
};
const file = (number: string, name: string) => getFile({ params: { number, name } } as never);

function service(method: string, body?: BodyInit, token = "service-token") {
  const headers = token ? { authorization: `Bearer ${token}` } : undefined;
  const request = new Request("https://web.example/api/quakes", { method, body, headers });
  return { request } as never;
}

describe("quake pages", () => {
  it("lists quakes newest first, one of them unmapped", async () => {
    const { quakes: events, page } = (await list()) as { quakes: EventSummary[]; page: number };
    expect(page).toBe(1);
    const quakes = events.flatMap(({ quake }) => (quake ? [quake] : []));
    expect(quakes).toHaveLength(events.length);
    const origins = quakes.map(({ origin }) => Date.parse(origin));
    expect(origins).toEqual(origins.toSorted((a, b) => b - a));
    expect(
      quakes.filter(({ files }) => files.length === 0).map(({ error }) => typeof error),
    ).toEqual(["string"]);
    expect(
      quakes.filter(({ files }) => layersOf(files).length === QUAKE_LAYERS.length),
    ).toHaveLength(2);
  });

  it("answers a page beyond the list, a non-number and a missing quake with not found", async () => {
    await expectHttpError(list("?page=99"), 404);
    await expectHttpError(quake("7x"), 404);
    await expectHttpError(quake("1"), 404);
  });

  it("serves every layer of a mapped quake, strongest at the epicentre", async () => {
    const { quake: detail } = (await quake("412")) as { quake: QuakeDetail };
    const follow = (url: RequestInfo | URL) => {
      const href = url instanceof Request ? url.url : url;
      const name = new URL(href, "https://web.example").pathname.split("/").at(-1) ?? "";
      return Promise.resolve(file("412", name));
    };
    const layers = await Promise.all(
      layersOf(detail.files).map((layer) => loadQuakeLayer(follow, "", layer, detail.documents)),
    );
    for (const { grid, stations } of layers) {
      const centre = valueAt(grid, detail.lon, detail.lat) ?? 0;
      expect(centre).toBeGreaterThan(valueAt(grid, grid.header.west, grid.header.south) ?? 0);
      expect(stations.length).toBeGreaterThan(0);
    }
    expect(valueAt(layers[0].grid, detail.lon, detail.lat)).toBeGreaterThanOrEqual(
      detail.largest_intensity ?? Infinity,
    );
  });

  it("serves a document from the row and refuses a file the quake does not list", async () => {
    const response = await file("412", "pga.json");
    expect(response.headers.get("content-type")).toContain("application/json");
    expect(await response.json()).toHaveProperty("unit");
    await expectHttpError(file("412", "nothing.json"), 404);
    await expectHttpError(file("398", "pga.u16"), 404);
  });
});

describe("quake publishing", () => {
  const grid = new Uint8Array([1, 2, 3, 4]);
  let detail: QuakeDetail;
  beforeAll(async () => {
    const { quake: mapped } = (await quake("412")) as { quake: QuakeDetail };
    detail = { ...mapped, number: 500, origin: "2026-12-15T01:00:00-05:00", files: ["pga.u16"] };
  });

  it("refuses a caller without the service token", async () => {
    await expectHttpError(listService(service("GET", undefined, "")), 401);
    await expectHttpError(listService(service("GET", undefined, "tsw_partner")), 401);
  });

  it("refuses a summary whose number differs from the path", async () => {
    const body = JSON.stringify(detail);
    await expectHttpError(
      putQuake({ ...(service("PUT", body) as object), params: { number: "501" } } as never),
      422,
    );
  });

  it("stores a published quake and serves its gzipped grid as sent", async () => {
    const gz = gzipSync(grid);
    const sent = { ...(service("PUT", gz) as object), params: { number: "500", name: "pga.u16" } };
    expect((await putGrid(sent as never)).status).toBe(204);
    const json = JSON.stringify(detail);
    const summary = { ...(service("PUT", json) as object), params: { number: "500" } };
    expect((await putQuake(summary as never)).status).toBe(204);

    const { quakes } = (await (await listService(service("GET"))).json()) as { quakes: Quake[] };
    expect(quakes[0]).toMatchObject({ number: 500, origin: "2026-12-15T06:00:00.000Z" });
    const response = await file("500", "pga.u16");
    expect(response.headers.get("content-encoding")).toBe("gzip");
    expect(new Uint8Array(await response.arrayBuffer())).toEqual(new Uint8Array(gz));
  });
});
