import { isHttpError } from "@sveltejs/kit";
import { beforeEach, describe, expect, it, vi } from "vitest";

const mocks = vi.hoisted(() => ({
  computeRequestConfig: vi.fn(),
  getSimulation: vi.fn(),
}));

vi.mock("#lib/server/compute-api.js", () => ({
  computeRequestConfig: mocks.computeRequestConfig,
}));
import { GET } from "../../routes/(app)/simulations/[id]/outputs/[name]/+server";

const SIM = { id: "sim-1", outputs: ["max_height_map"] };

function context(overrides: Record<string, unknown> = {}) {
  return {
    params: { id: "sim-1", name: "max_height_map" },
    locals: {
      user: { id: "user-1" },
      simulationRepository: { getSimulation: mocks.getSimulation },
    },
    fetch: vi.fn(),
    ...overrides,
  };
}

async function expectHttpError(action: unknown, status: number) {
  try {
    await action;
    throw new Error("expected handler to throw");
  } catch (caught) {
    expect(isHttpError(caught)).toBe(true);
    if (isHttpError(caught)) expect(caught.status).toBe(status);
  }
}

describe("output download route", () => {
  beforeEach(() => {
    vi.resetAllMocks();
    mocks.getSimulation.mockResolvedValue(SIM);
    mocks.computeRequestConfig.mockReturnValue({
      url: "https://compute.example",
      headers: { authorization: "Bearer token" },
    });
  });

  it("requires an authenticated user before querying the simulation", async () => {
    await expectHttpError(GET(context({ locals: { user: null } }) as never), 401);

    expect(mocks.getSimulation).not.toHaveBeenCalled();
  });

  it("returns not found without contacting compute for an unknown simulation", async () => {
    mocks.getSimulation.mockResolvedValue(undefined);

    await expectHttpError(GET(context() as never), 404);

    expect(mocks.computeRequestConfig).not.toHaveBeenCalled();
  });

  it.each([
    ["a compute error", 500, 502],
    ["deleted files", 410, 410],
  ])("turns %s into an error page", async (_name, upstream, expected) => {
    const fetch = vi.fn().mockResolvedValue(new Response(null, { status: upstream }));

    await expectHttpError(GET(context({ fetch }) as never), expected);
  });

  it("redirects the owner to the signed URL with the API's cache lifetime", async () => {
    const signed = "https://bucket.example/sim-1/zmax.u16?X-Amz-Signature=x";
    const fetch = vi.fn().mockResolvedValue(
      new Response(null, {
        status: 307,
        headers: {
          location: signed,
          "cache-control": "private, max-age=900",
          "set-cookie": "compute=leak",
        },
      }),
    );

    const response = await GET(context({ fetch }) as never);

    expect(response.status).toBe(302);
    expect(response.headers.get("location")).toBe(signed);
    expect(response.headers.get("cache-control")).toBe("private, max-age=900");
    expect(response.headers.get("set-cookie")).toBeNull();
    expect(mocks.getSimulation).toHaveBeenCalledWith("user-1", "sim-1");
    expect(fetch).toHaveBeenCalledExactlyOnceWith(
      "https://compute.example/api/v1/jobs/sim-1/outputs/max_height_map",
      { headers: { authorization: "Bearer token" }, redirect: "manual" },
    );
  });

  it("passes on an output the job row keeps", async () => {
    const fetch = vi.fn().mockResolvedValue(
      new Response('{"stations":[]}', {
        headers: {
          "content-type": "application/json",
          "content-encoding": "gzip",
          "content-length": "40",
          "cache-control": "private, max-age=604800, immutable",
          "set-cookie": "compute=leak",
        },
      }),
    );

    const response = await GET(context({ fetch }) as never);

    expect(response.status).toBe(200);
    expect(response.headers.get("content-type")).toBe("application/json");
    expect(response.headers.get("cache-control")).toBe("private, max-age=604800, immutable");
    expect(response.headers.get("content-length")).toBeNull();
    expect(response.headers.get("set-cookie")).toBeNull();
    expect(await response.json()).toEqual({ stations: [] });
  });

  it("relays a file from a store the browser cannot reach", async () => {
    const signed = "http://storage:9000/sim-1/zmax.u16?X-Amz-Signature=x";
    const fetch = vi.fn((url: string) =>
      Promise.resolve(
        url === signed
          ? new Response(new Uint8Array([1, 2, 3]), {
              headers: {
                "content-type": "application/octet-stream",
                "content-disposition": 'attachment; filename="zmax.u16"',
                "content-encoding": "gzip",
                "content-length": "40",
              },
            })
          : new Response(null, {
              status: 307,
              headers: {
                location: signed,
                "cache-control": "private, max-age=900",
              },
            }),
      ),
    );

    const response = await GET(context({ fetch }) as never);

    expect(response.status).toBe(200);
    expect(response.headers.get("location")).toBeNull();
    expect(response.headers.get("content-type")).toBe("application/octet-stream");
    expect(response.headers.get("content-disposition")).toBe('attachment; filename="zmax.u16"');
    expect(response.headers.get("cache-control")).toBe("private, max-age=900");
    expect(response.headers.get("content-encoding")).toBeNull();
    expect(response.headers.get("content-length")).toBeNull();
    expect(new Uint8Array(await response.arrayBuffer())).toEqual(new Uint8Array([1, 2, 3]));
  });
});
