import { isRedirect } from "@sveltejs/kit";
import { afterAll, describe, expect, it, vi } from "vitest";

import { openTestDatabase } from "../../test/d1.ts";
import { statusOf } from "../../test/http-error.ts";
import { simulation } from "#lib/server/db/schema.js";

import {
  actions as simulationActions,
  load as simulationLoad,
} from "./(data)/(map)/simulations/[id]/+page.server";
import { load as galleryLoad } from "./(data)/gallery/+page.server";

const mocks = vi.hoisted(() => ({ env: {} as Record<string, unknown> }));
vi.mock("cloudflare:workers", () => ({ env: mocks.env }));
vi.mock("$app/server", () => ({}));

const { db, env, addUser, close } = await openTestDatabase();
Object.assign(mocks.env, env);
afterAll(close);

const PARAMS = { Mw: 8.4, h: 25, lat0: -12.1, lon0: -77.2, origin: "2026-10-09T09:30:00Z" };
const FINISHED = new Date("2026-10-09T11:00:00Z");
await addUser("user-sharer");
await addUser("user-2");
/** Runs of one owner in each sharing state; only a completed run can be seen by others. */
const RUNS = [
  { id: "sim-public", visibility: "public", status: "completed", finishedAt: FINISHED },
  {
    id: "sim-public-newer",
    visibility: "public",
    status: "completed",
    finishedAt: new Date("2026-10-10T11:00:00Z"),
  },
  { id: "sim-unlisted", visibility: "unlisted", status: "completed", finishedAt: FINISHED },
  { id: "sim-public-running", visibility: "public", status: "running", finishedAt: null },
  { id: "sim-private", visibility: "private", status: "completed", finishedAt: FINISHED },
  {
    id: "sim-to-share",
    visibility: "private",
    status: "completed",
    finishedAt: new Date("2026-10-08T11:00:00Z"),
  },
] as const;
await db.insert(simulation).values(
  RUNS.map((run) => ({
    ...run,
    userId: "user-sharer",
    model: "forecast" as const,
    params: PARAMS,
  })),
);

/** The headers a load set, keyed by name, for the last `context` built. */
let headers: Record<string, string> = {};

function context(user: string | null, id: string) {
  headers = {};
  return {
    params: { id },
    url: new URL("https://web.example/"),
    locals: { user: user === null ? null : { id: user } },
    setHeaders: (set: Record<string, string>) => Object.assign(headers, set),
  } as never;
}

async function expectSignIn(id: string) {
  try {
    await simulationLoad(context(null, id));
    throw new Error("expected load to redirect");
  } catch (caught) {
    expect(isRedirect(caught)).toBe(true);
    if (isRedirect(caught)) expect(caught.location).toBe("/login?redirectTo=%2F");
  }
}

async function open(user: string | null, id: string) {
  const { sim } = (await simulationLoad(context(user, id))) as { sim: Record<string, unknown> };
  return sim;
}

describe("shared simulation load", () => {
  it.each(["sim-private", "sim-public-running", "missing"])(
    "sends a signed-out visitor of %s to sign in",
    expectSignIn,
  );

  it("answers not found for another user's private run", async () => {
    expect(await statusOf(simulationLoad(context("user-2", "sim-private")))).toBe(404);
  });

  it.each([
    { id: "sim-public", viewer: null, robots: undefined },
    { id: "sim-public", viewer: "user-2", robots: undefined },
    { id: "sim-unlisted", viewer: null, robots: "noindex" },
    { id: "sim-unlisted", viewer: "user-2", robots: "noindex" },
  ])(
    "opens the completed shared run $id to $viewer, robots $robots",
    async ({ id, viewer, robots }) => {
      const sim = await open(viewer, id);
      expect(sim).toMatchObject({ id, owned: false });
      expect(sim).not.toHaveProperty("userId");
      expect(headers["x-robots-tag"]).toBe(robots);
    },
  );

  it("marks the owner's own run as owned", async () => {
    expect(await open("user-sharer", "sim-private")).toMatchObject({
      id: "sim-private",
      owned: true,
      visibility: "private",
    });
  });
});

describe("share action", () => {
  function share(user: string | null, id: string, visibility: string) {
    const form = new FormData();
    form.set("visibility", visibility);
    return simulationActions.share({
      params: { id },
      locals: { user: user === null ? null : { id: user } },
      request: new Request("https://web.example/", { method: "POST", body: form }),
    } as never);
  }

  it("lets the owner make a completed run unlisted, then private again", async () => {
    expect(await share("user-sharer", "sim-to-share", "unlisted")).toEqual({ shared: "unlisted" });
    expect(await open(null, "sim-to-share")).toMatchObject({ visibility: "unlisted" });

    expect(await share("user-sharer", "sim-to-share", "private")).toEqual({ shared: "private" });
    await expectSignIn("sim-to-share");
  });

  it("refuses a stranger, an unfinished run and an unknown choice", async () => {
    expect(await statusOf(share(null, "sim-to-share", "public"))).toBe(401);
    expect(await statusOf(share("user-2", "sim-to-share", "public"))).toBe(404);
    expect(await statusOf(share("user-sharer", "sim-public-running", "public"))).toBe(404);
    expect(await share("user-sharer", "sim-to-share", "everyone")).toMatchObject({
      status: 400,
      data: { shareError: "Elija quién puede verla." },
    });
  });
});

describe("gallery load", () => {
  it("lists only completed public runs, newest finished first, without their owner", async () => {
    const { simulations } = (await galleryLoad({} as never)) as { simulations: { id: string }[] };
    expect(simulations.map((sim) => sim.id)).toEqual(["sim-public-newer", "sim-public"]);
    for (const sim of simulations) expect(sim).not.toHaveProperty("userId");
  });
});
