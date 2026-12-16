import { isHttpError, isRedirect } from "@sveltejs/kit";
import { afterAll, beforeEach, describe, expect, it, vi } from "vitest";

import { openTestDatabase } from "../../test/d1.ts";
import type { Quake } from "#lib/schema/quake.js";
import { putQuake } from "#lib/server/quakes.js";

import { load as memberLayoutLoad } from "./(app)/+layout.server";
import { load as newLoad } from "./(app)/new/+page.server";
import { load as listLoad } from "./(app)/simulations/+page.server";
import { load as simulationLoad } from "./(app)/simulations/[id]/+page.server";
import { load as rootLoad } from "./(site)/+page.server";
import { load as appLayoutLoad } from "./+layout.server";
import { computeClient } from "#lib/server/compute-api.js";

const mocks = vi.hoisted(() => ({
  listSimulations: vi.fn(),
  getSimulation: vi.fn(),
  env: {} as Record<string, unknown>,
}));
vi.mock("cloudflare:workers", () => ({ env: mocks.env }));

const { env, close } = await openTestDatabase();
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

// The node test environment cannot load the Svelte components imported by
// superforms. These loads only need the values returned by superValidate.
vi.mock("sveltekit-superforms", () => ({
  message: vi.fn(),
  superValidate: (data: unknown) => Promise.resolve({ data }),
}));
vi.mock("sveltekit-superforms/adapters", () => ({ zod4: () => "adapter" }));
// The real modules read private environment variables from SvelteKit.
vi.mock("#lib/server/compute-api.js", () => ({ computeClient: vi.fn() }));
vi.mock("#lib/server/submit-simulation.js", () => ({ submitSimulation: vi.fn() }));
vi.mock("$app/env/private", () => ({ ADMIN_EMAILS: "ops@example.com" }));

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

function context(overrides: Record<string, unknown> = {}) {
  return {
    params: { id: "sim-1" },
    url: new URL("https://web.example/"),
    locals: {
      user: { id: "user-1" },
      simulationRepository: {
        listSimulations: mocks.listSimulations,
        getSimulation: mocks.getSimulation,
      },
    },
    ...overrides,
  };
}

const PAST = {
  id: "sim-1",
  createdAt: new Date("2026-10-09T10:00:00Z"),
  status: "running",
  params: { Mw: 8.4, h: 25, lat0: -12.1, lon0: -77.2, origin: "2026-10-09T09:30:00Z" },
  calculation: { tsunami_warning: "alerta de tsunami" },
  step: "propagation",
  stepIndex: 3,
  totalSteps: 8,
};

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
      url: new URL("https://web.example/quakes"),
    } as never);

    expect(result).toEqual({ user: null });
  });

  it("sends a signed-in user from the landing page to their simulations", async () => {
    await expectRedirect(
      () => rootLoad({ locals: { user: { id: "u" } }, fetch } as never),
      "/simulations",
    );
  });

  it("gives a visitor the newest quakes, the newest forecast and a quake in the model's range", async () => {
    const GET = vi.fn(() =>
      Promise.resolve({ data: { forecasts: [{ event: "b" }, { event: "a" }] } }),
    );
    vi.mocked(computeClient).mockReturnValue({ GET } as never);

    const result = await rootLoad({ locals: { user: null }, fetch } as never);

    expect(result).toMatchObject({
      recentQuakes: REPORTS.slice(0, 3),
      latestForecast: [{ event: "b" }],
      reportPreset: { number: 3, values: { magnitude: 7.9 } },
    });
  });

  it("hides only the rows of a feed that fails on the landing page", async () => {
    const failed = { data: undefined, response: new Response(null, { status: 503 }) };
    vi.mocked(computeClient).mockReturnValue({ GET: () => Promise.resolve(failed) } as never);

    const result = (await rootLoad({ locals: { user: null }, fetch } as never)) as {
      recentQuakes: Quake[];
      latestForecast: unknown;
    };

    expect(result.latestForecast).toBeNull();
    expect(result.recentQuakes).toHaveLength(3);
  });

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
  beforeEach(() => vi.resetAllMocks());

  it("requires authentication before reading simulations", async () => {
    await expectHttpError(listLoad({ locals: { user: null } } as never), 401);

    expect(mocks.listSimulations).not.toHaveBeenCalled();
  });

  it("sends a user with no simulations straight to the new-simulation form", async () => {
    mocks.listSimulations.mockResolvedValue([]);

    try {
      await listLoad(context() as never);
      throw new Error("expected a redirect");
    } catch (caught) {
      expect(isRedirect(caught)).toBe(true);
      if (isRedirect(caught)) expect(caught.location).toBe("/new");
    }
  });

  it("returns the signed-in user's simulations as rows without the result tables", async () => {
    mocks.listSimulations.mockResolvedValue([PAST]);

    const result = await listLoad(context() as never);

    expect(mocks.listSimulations).toHaveBeenCalledWith("user-1");
    expect(result).toEqual({
      simulations: [
        {
          id: "sim-1",
          createdAt: PAST.createdAt,
          status: "running",
          magnitude: 8.4,
          latitude: -12.1,
          longitude: -77.2,
          warning: "alerta de tsunami",
          progress: { label: "Propagación del tsunami", percent: 31, position: "3 de 8" },
        },
      ],
    });
  });
});

async function loadNewForm(path = "/new") {
  const result = (await newLoad(
    context({ url: new URL(`https://web.example${path}`) }) as never,
  )) as { form: { data: Record<string, unknown> & { datetime: string } } };
  return result.form;
}

describe("new simulation load", () => {
  beforeEach(() => vi.resetAllMocks());

  it("starts from a default source with the current time", async () => {
    const before = Date.now();
    const form = await loadNewForm();

    expect(form.data).toMatchObject({ magnitude: 7.5, latitude: -20.5, longitude: -70.5 });
    expect(Date.parse(`${form.data.datetime}:00Z`)).toBeGreaterThan(before - 120_000);
    expect(mocks.getSimulation).not.toHaveBeenCalled();
  });

  it("repeats the source of one of the user's own simulations", async () => {
    mocks.getSimulation.mockResolvedValue(PAST);

    const form = await loadNewForm("/new?from=sim-1");

    expect(mocks.getSimulation).toHaveBeenCalledWith("user-1", "sim-1");
    expect(form.data).toMatchObject({
      magnitude: 8.4,
      depth: 25,
      latitude: -12.1,
      longitude: -77.2,
      datetime: "2026-10-09T09:30",
    });
  });

  it("ignores a simulation that is not the user's", async () => {
    mocks.getSimulation.mockResolvedValue(undefined);

    const form = await loadNewForm("/new?from=someone-elses");

    expect(form.data).toMatchObject({ magnitude: 7.5, latitude: -20.5 });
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
  beforeEach(() => vi.resetAllMocks());

  it("returns the owned simulation", async () => {
    mocks.getSimulation.mockResolvedValue(PAST);

    const result = await simulationLoad(context() as never);

    expect(result).toEqual({ sim: PAST });
    expect(mocks.getSimulation).toHaveBeenCalledWith("user-1", "sim-1");
  });

  it("returns not found when the simulation is not owned by the user", async () => {
    mocks.getSimulation.mockResolvedValue(undefined);

    await expectHttpError(simulationLoad(context() as never), 404);
  });
});
