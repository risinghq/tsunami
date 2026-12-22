import { isHttpError, isRedirect } from "@sveltejs/kit";
import { eq } from "drizzle-orm";
import { afterAll, describe, expect, it, vi } from "vitest";

import { openTestDatabase } from "../../test/d1.ts";
import { simulation } from "#lib/server/db/schema.js";

import { actions } from "./(app)/(map)/new/+page.server";
import { GET as status } from "./(data)/(map)/simulations/[id]/status/+server";

const mocks = vi.hoisted(() => ({ env: {} as Record<string, unknown> }));
vi.mock("cloudflare:workers", () => ({ env: mocks.env }));
vi.mock("$app/server", () => ({}));

const { db, env, addUser, close } = await openTestDatabase();
Object.assign(mocks.env, env);
afterAll(close);
await addUser("user-1");
await addUser("user-2");

const VALID = {
  magnitude: "8.4",
  depth: "25",
  latitude: "-12.1",
  longitude: "-77.2",
  datetime: "2026-10-09T09:30",
  model: "forecast",
};

function post(fields: Record<string, string>, user: string | null = "user-1") {
  const request = new Request("https://web.example/new", {
    method: "POST",
    body: new URLSearchParams(fields),
  });
  return actions.default({
    request,
    locals: { user: user === null ? null : { id: user } },
  } as never);
}

async function thrown(run: unknown): Promise<unknown> {
  try {
    await run;
  } catch (caught) {
    return caught;
  }
  throw new Error("expected the handler to throw");
}

const runsOf = (userId: string) =>
  db.select().from(simulation).where(eq(simulation.userId, userId));

const poll = (id: string, user: string | null) =>
  status({ params: { id }, locals: { user: user === null ? null : { id: user } } } as never);

describe("submitting a simulation", () => {
  it.each([
    ["a magnitude below the model's range", { ...VALID, magnitude: "5" }],
    ["a point outside the Pacific grid", { ...VALID, longitude: "-40" }],
    ["an impossible date", { ...VALID, datetime: "2026-02-31T09:30" }],
    ["an unknown model", { ...VALID, model: "fast" }],
  ])("refuses %s and queues nothing", async (_, fields) => {
    expect(await post(fields)).toMatchObject({ status: 400 });
    expect(await runsOf("user-1")).toEqual([]);
  });

  it("sends a signed-out visitor to sign in", async () => {
    const caught = await thrown(post(VALID, null));
    expect(isRedirect(caught) && caught.location).toBe("/login");
  });

  it("queues a valid source for the user and opens its page, which polls its progress", async () => {
    const caught = await thrown(post(VALID));
    const [run] = await runsOf("user-1");

    expect(isRedirect(caught) && caught.location).toBe(`/simulations/${run.id}`);
    expect(run).toMatchObject({
      status: "queued",
      model: "forecast",
      params: { Mw: 8.4, h: 25, lat0: -12.1, lon0: -77.2, origin: "2026-10-09T09:30:00Z" },
    });

    const response = await poll(run.id, "user-1");
    expect(response.headers.get("cache-control")).toBe("no-store");
    expect(await response.json()).toMatchObject({
      status: "queued",
      jobs: [{ kind: "wave", status: "queued" }],
      outputs: [],
    });
  });

  it("shows a run's progress to its owner only", async () => {
    const [run] = await runsOf("user-1");
    const statusFor = async (user: string | null) => {
      const caught = await thrown(poll(run.id, user));
      return isHttpError(caught) && caught.status;
    };

    expect(await statusFor(null)).toBe(401);
    expect(await statusFor("user-2")).toBe(404);
  });
});
