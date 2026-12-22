import { isHttpError, isRedirect } from "@sveltejs/kit";
import { afterAll, describe, expect, it, vi } from "vitest";

import { openTestDatabase } from "../../test/d1.ts";
import type { ForecastSummary } from "#lib/schema/forecast.js";
import type { Quake } from "#lib/schema/quake.js";
import { job, simulation } from "#lib/server/db/schema.js";
import { putForecast } from "#lib/server/forecasts.js";
import { putQuake } from "#lib/server/quakes.js";

import { load as memberLayoutLoad } from "./(app)/+layout.server";
import { load as newLoad } from "./(app)/(map)/new/+page.server";
import { load as simulationLoad } from "./(data)/(map)/simulations/[id]/+page.server";
import { load as listLoad } from "./(app)/simulations/+page.server";
import { load as rootLoad } from "./(site)/+page.server";
import { load as appLayoutLoad } from "./+layout.server";

const mocks = vi.hoisted(() => ({ env: {} as Record<string, unknown> }));
vi.mock("cloudflare:workers", () => ({ env: mocks.env }));
vi.mock("$app/server", () => ({}));
vi.mock("$app/env/private", () => ({ ADMIN_EMAILS: "ops@example.com" }));

const { db, env, addUser, close } = await openTestDatabase();
Object.assign(mocks.env, env);
afterAll(close);

/** An unmapped IGP report off Nazca; a higher number is a later report. */
function report(number: number, magnitude: number): Quake {
  const origin = `2026-11-02T0${number}:14:37.000Z`;
  const place = { lat: -15.6, lon: -75.2, depth: 28_600 };
  return {
    number,
    magnitude,
    origin,
    mapped_at: origin,
    ...place,
    stations: 0,
    records: 0,
    files: [],
  };
}
const REPORTS = [report(4, 5.1), report(3, 7.9), report(2, 6.0), report(1, 8.0)];
await Promise.all(REPORTS.map((quake) => putQuake({ ...quake, documents: {} })));

function forecast(event: string, origin: string): ForecastSummary {
  return {
    event,
    origin,
    lon: -77,
    lat: -12,
    depth: 20,
    magnitude: 8,
    magnitude_type: "mww",
    place: "off Lima",
    fault: "table",
    simulation_id: crypto.randomUUID(),
    status: "completed",
    files: [],
    updated_at: origin,
  };
}
const NEWER = forecast("us7000b", "2026-11-03T00:00:00Z");
await putForecast(NEWER);
await putForecast(forecast("us7000a", "2026-11-01T00:00:00Z"));

const PARAMS = { Mw: 8.4, h: 25, lat0: -12.1, lon0: -77.2, origin: "2026-10-09T09:30:00Z" };
const RUNNING = {
  id: "sim-running",
  userId: "user-1",
  model: "forecast",
  status: "running",
  params: PARAMS,
  calculation: { tsunami_warning: "alerta de tsunami" },
  documents: { summary: { ok: true } },
  createdAt: new Date("2026-10-09T10:00:00Z"),
} as const;
await addUser("user-1");
await addUser("user-2");
await addUser("user-empty");
await db.insert(simulation).values([
  RUNNING as never,
  {
    id: "sim-old",
    userId: "user-1",
    model: "legacy",
    status: "failed",
    params: { ...PARAMS, Mw: 7 },
    createdAt: new Date("2026-10-01T10:00:00Z"),
  },
  { id: "sim-other", userId: "user-2", model: "forecast", status: "queued", params: PARAMS },
]);
await db.insert(job).values({
  id: "job-running",
  simulationId: RUNNING.id,
  kind: "wave",
  status: "running",
  step: "propagation",
  stepIndex: 3,
  totalSteps: 8,
  leaseToken: "lease",
  createdAt: RUNNING.createdAt,
});

async function expectHttpError(action: unknown, status: number) {
  try {
    await action;
    throw new Error("expected load to throw");
  } catch (caught) {
    expect(isHttpError(caught)).toBe(true);
    if (isHttpError(caught)) expect(caught.status).toBe(status);
  }
}

async function expectRedirect(run: () => unknown, location: string) {
  try {
    await run();
    throw new Error("expected load to redirect");
  } catch (caught) {
    expect(isRedirect(caught)).toBe(true);
    if (isRedirect(caught)) {
      expect(caught.status).toBe(303);
      expect(caught.location).toBe(location);
    }
  }
}

function context(user = "user-1", path = "/", id = "sim-running") {
  return {
    params: { id },
    url: new URL(`https://web.example${path}`),
    locals: { user: { id: user } },
    setHeaders: () => {},
  } as never;
}

describe("app layout load", () => {
  it("sends a signed-out visitor of a member page to sign in and back to where they were going", async () => {
    await expectRedirect(
      () =>
        memberLayoutLoad({
          locals: { user: null },
          url: new URL("https://web.example/simulations/abc?tab=1"),
        } as never),
      "/login?redirectTo=%2Fsimulations%2Fabc%3Ftab%3D1",
    );
  });

  it("lets a signed-out visitor through to the public pages", () => {
    const result = appLayoutLoad({
      locals: { user: null },
      url: new URL("https://web.example/events"),
    } as never);

    expect(result).toEqual({ user: null });
  });

  it.each([
    ["a visitor", null],
    ["a signed-in user", { id: "u" }],
  ])(
    "gives %s the newest quakes, the newest forecast and a quake in the model's range",
    async (_, user) => {
      const result = await rootLoad({ locals: { user } } as never);

      expect(result).toMatchObject({
        recentQuakes: REPORTS.slice(0, 3),
        latestForecast: [NEWER],
        reportPreset: { number: 3, values: { magnitude: 7.9 } },
      });
    },
  );

  it("gives the header only the name, the email and whether the user is an admin", () => {
    const load = (email: string) =>
      appLayoutLoad({
        locals: { user: { id: "user-1", name: "Ana", email, emailVerified: true, image: "x" } },
        url: new URL("https://web.example/new"),
      } as never);

    expect(load("ana@example.com")).toEqual({
      user: { name: "Ana", email: "ana@example.com", admin: false },
    });
    expect(load("ops@example.com")).toEqual({
      user: { name: "Ana", email: "ops@example.com", admin: true },
    });
  });
});

describe("simulation list load", () => {
  it("requires authentication", async () => {
    await expectHttpError(listLoad({ locals: { user: null } } as never), 401);
  });

  it("sends a user with no simulations straight to the new-simulation form", async () => {
    await expectRedirect(() => listLoad(context("user-empty")), "/new");
  });

  it("lists only the user's own runs, newest first, as rows without the result tables", async () => {
    const result = await listLoad(context());

    expect(result).toEqual({
      simulations: [
        {
          id: "sim-running",
          createdAt: RUNNING.createdAt,
          status: "running",
          magnitude: 8.4,
          latitude: -12.1,
          longitude: -77.2,
          warning: "alerta de tsunami",
          progress: { label: "Propagación del tsunami", percent: 31, position: "3 de 8" },
        },
        expect.objectContaining({ id: "sim-old", status: "failed", progress: null }),
      ],
    });
  });
});

async function loadNewForm(path = "/new") {
  const result = (await newLoad(context("user-1", path))) as {
    form: { data: Record<string, unknown> & { datetime: string } };
  };
  return result.form;
}

describe("new simulation load", () => {
  it("starts from a default source with the current time", async () => {
    const before = Date.now();
    const form = await loadNewForm();

    expect(form.data).toMatchObject({ magnitude: 7.5, latitude: -12.25, longitude: -77.8 });
    expect(Date.parse(`${form.data.datetime}:00Z`)).toBeGreaterThan(before - 120_000);
  });

  it("repeats the source and model of one of the user's own simulations", async () => {
    const form = await loadNewForm("/new?from=sim-old");

    expect(form.data).toMatchObject({
      magnitude: 7,
      depth: 25,
      latitude: -12.1,
      longitude: -77.2,
      datetime: "2026-10-09T09:30",
      model: "legacy",
    });
  });

  it("ignores a simulation that is not the user's", async () => {
    const form = await loadNewForm("/new?from=sim-other");

    expect(form.data).toMatchObject({ magnitude: 7.5, latitude: -12.25 });
  });

  it("starts from an IGP quake report", async () => {
    const form = await loadNewForm("/new?quake=3");

    expect(form.data).toMatchObject({
      magnitude: 7.9,
      depth: 29,
      latitude: -15.6,
      longitude: -75.2,
      datetime: "2026-11-02T03:14",
    });
  });

  it("refuses a quake number that is not one or that IGP never reported", async () => {
    await expectHttpError(loadNewForm("/new?quake=abc"), 404);
    await expectHttpError(loadNewForm("/new?quake=1042"), 404);
  });
});

describe("simulation detail load", () => {
  it("returns the owned run with its documents and without its lease", async () => {
    const { sim } = (await simulationLoad(context())) as { sim: Record<string, unknown> };

    expect(sim).toMatchObject({
      id: "sim-running",
      status: "running",
      params: PARAMS,
      documents: RUNNING.documents,
    });
    expect(sim.jobs).toEqual([expect.objectContaining({ kind: "wave", step: "propagation" })]);
    expect((sim.jobs as object[])[0]).not.toHaveProperty("leaseToken");
  });

  it("answers not found for another user's run and for no run", async () => {
    await expectHttpError(simulationLoad(context("user-1", "/", "sim-other")), 404);
    await expectHttpError(simulationLoad(context("user-1", "/", "missing")), 404);
  });
});
