import { eq } from "drizzle-orm";
import { afterAll, describe, expect, it, vi } from "vitest";

import { openTestDatabase } from "../../../../test/d1.ts";
import { simulation } from "#lib/server/db/schema.js";
import { listForecasts } from "#lib/server/forecasts.js";

import { GET as forecastFile } from "../../../routes/(data)/(map)/forecasts/[event]/files/[name]/+server";
import { GET as runFile } from "../../../routes/(app)/(map)/simulations/[id]/outputs/[name]/+server";
import { DEMO_USER } from "./canned.js";
import { preparePreview } from "./database.js";

const mocks = vi.hoisted(() => ({ env: {} as Record<string, unknown> }));
vi.mock("cloudflare:workers", () => ({ env: mocks.env }));

const { db, env, close } = await openTestDatabase({ migrate: false });
Object.assign(mocks.env, env);
afterAll(close);

await preparePreview(Date.now());

describe("the preview database", () => {
  it("serves every file a demo run lists to the demo user", async () => {
    const rows = await db.select().from(simulation).where(eq(simulation.userId, DEMO_USER.id));
    const files = rows.flatMap(({ id, outputs }) => (outputs ?? []).map((name) => ({ id, name })));
    expect(files.length).toBeGreaterThan(0);
    const responses = await Promise.all(
      files.map((params) =>
        Promise.resolve(runFile({ params, locals: { user: DEMO_USER } } as never)),
      ),
    );
    expect(files.filter((_, index) => responses[index].status !== 200)).toEqual([]);
  });

  it("serves every file a forecast lists to signed-out readers", async () => {
    const forecasts = await listForecasts();
    const files = forecasts.flatMap(({ event, files: names }) =>
      names.map((name) => ({ event, name })),
    );
    expect(files.length).toBeGreaterThan(0);
    const responses = await Promise.all(
      files.map((params) =>
        Promise.resolve(forecastFile({ params, locals: { user: null } } as never)),
      ),
    );
    expect(files.filter((_, index) => responses[index].status !== 200)).toEqual([]);
  });

  it("leaves a prepared database alone", async () => {
    const before = await db.$count(simulation);
    await preparePreview(Date.now());
    expect(await db.$count(simulation)).toBe(before);
  });
});
