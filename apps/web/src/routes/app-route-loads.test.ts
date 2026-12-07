import { isHttpError, isRedirect } from "@sveltejs/kit";
import { beforeEach, describe, expect, it, vi } from "vitest";

import { load as memberLayoutLoad } from "./(app)/(member)/+layout.server";
import { actions as adminActions, load as adminLoad } from "./(app)/(member)/admin/+page.server";
import { load as newLoad } from "./(app)/(member)/new/+page.server";
import { load as listLoad } from "./(app)/(member)/simulations/+page.server";
import { load as simulationLoad } from "./(app)/(member)/simulations/[id]/+page.server";
import { load as appLayoutLoad } from "./(app)/+layout.server";
import { load as rootLoad } from "./(app)/+page.server";
import { computeClient } from "#lib/server/compute-api.js";

const mocks = vi.hoisted(() => ({
  listSimulations: vi.fn(),
  getSimulation: vi.fn(),
}));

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

function expectRedirect(run: () => unknown, location: string) {
  try {
    run();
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
  it("sends a signed-out visitor of a member page to sign in and back to where they were going", () => {
    expectRedirect(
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

  it("shows a visitor the landing page and sends a user to their simulations", () => {
    expect(rootLoad({ locals: { user: null } } as never)).toBeUndefined();
    expectRedirect(() => rootLoad({ locals: { user: { id: "u" } } } as never), "/simulations");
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
    const GET = vi.fn().mockResolvedValue({
      data: {
        magnitude: 7.1,
        depth: 28_600,
        lat: -15.6,
        lon: -75.2,
        origin: "2026-11-02T08:14:37Z",
      },
      response: { status: 200 },
    });
    vi.mocked(computeClient).mockReturnValue({ GET } as never);

    const form = await loadNewForm("/new?quake=1042");

    expect(GET).toHaveBeenCalledWith("/api/v1/quakes/{number}", {
      params: { path: { number: 1042 } },
    });
    expect(form.data).toMatchObject({
      magnitude: 7.1,
      depth: 29,
      latitude: -15.6,
      longitude: -75.2,
      datetime: "2026-11-02T08:14",
    });
  });

  it("refuses a quake number that is not one", async () => {
    await expectHttpError(loadNewForm("/new?quake=abc"), 404);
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

describe("admin load", () => {
  beforeEach(() => vi.resetAllMocks());

  const admin = { id: "user-1", email: "ops@example.com", emailVerified: true };
  const adminContext = (user: object) => ({ locals: { user }, fetch }) as never;

  it("answers not found to a user who is not an admin, without calling the compute service", async () => {
    await expectHttpError(adminLoad(adminContext({ ...admin, email: "ana@example.com" })), 404);
    await expectHttpError(adminLoad(adminContext({ ...admin, emailVerified: false })), 404);

    expect(computeClient).not.toHaveBeenCalled();
  });

  it("gives an admin the compute service's overview", async () => {
    const overview = { workers: [], queue: { queued: 0 }, recent_jobs: [] };
    const GET = vi.fn().mockResolvedValue({ data: overview, response: new Response() });
    vi.mocked(computeClient).mockReturnValue({ GET } as never);

    const result = await adminLoad(adminContext(admin));

    expect(GET).toHaveBeenCalledWith("/api/v1/admin/overview");
    expect(result).toMatchObject({ overview });
  });

  it("answers 502 when the compute service does not answer", async () => {
    const GET = vi
      .fn()
      .mockResolvedValue({ data: undefined, response: new Response(null, { status: 503 }) });
    vi.mocked(computeClient).mockReturnValue({ GET } as never);

    await expectHttpError(adminLoad(adminContext(admin)), 502);
  });

  const formContext = (user: object, fields: Record<string, string>) => {
    const body = new FormData();
    for (const [name, value] of Object.entries(fields)) body.set(name, value);
    const request = new Request("https://web.example/admin", { method: "POST", body });
    return { locals: { user }, fetch, request } as never;
  };

  it("issues an enrollment code for the institution an admin names", async () => {
    const enrollment = { code: "tse_x", institution: "IGP", expires_at: "2026-12-14T00:00:00Z" };
    const POST = vi.fn().mockResolvedValue({ data: enrollment, response: new Response() });
    vi.mocked(computeClient).mockReturnValue({ POST } as never);

    const result = await adminActions.enroll(formContext(admin, { institution: "  IGP " }));

    expect(POST).toHaveBeenCalledWith("/api/v1/admin/enrollments", {
      body: { institution: "IGP" },
    });
    expect(result).toEqual({ enrollment });
  });

  it("keeps a blank or overlong institution from the compute service", async () => {
    const POST = vi.fn();
    vi.mocked(computeClient).mockReturnValue({ POST } as never);

    for (const institution of ["   ", "x".repeat(81)]) {
      const result = await adminActions.enroll(formContext(admin, { institution }));
      expect(result).toMatchObject({ status: 400 });
    }
    expect(POST).not.toHaveBeenCalled();
  });

  it("revokes a worker for an admin and refuses anyone else", async () => {
    const POST = vi.fn().mockResolvedValue({ response: new Response(null, { status: 204 }) });
    vi.mocked(computeClient).mockReturnValue({ POST } as never);
    const fields = { worker_id: "worker-1" };

    await expectHttpError(
      adminActions.revoke(formContext({ ...admin, email: "ana@example.com" }, fields)),
      404,
    );
    expect(POST).not.toHaveBeenCalled();

    expect(await adminActions.revoke(formContext(admin, fields))).toEqual({ revoked: "worker-1" });
    expect(POST).toHaveBeenCalledWith("/api/v1/admin/remote-workers/{worker_id}/revoke", {
      params: { path: { worker_id: "worker-1" } },
    });
  });
});
