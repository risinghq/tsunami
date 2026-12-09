import { isHttpError } from "@sveltejs/kit";
import { beforeEach, describe, expect, it, vi } from "vitest";

const mocks = vi.hoisted(() => ({ computeRequestConfig: vi.fn(), GET: vi.fn() }));

vi.mock("#lib/server/compute-api.js", () => ({
  computeRequestConfig: mocks.computeRequestConfig,
  computeClient: () => ({ GET: mocks.GET }),
}));
import { load as loadQuake } from "../../routes/(site)/quakes/[number]/+page.server";
import { GET as getFile } from "../../routes/(site)/quakes/[number]/files/[name]/+server";
import { load as loadList } from "../../routes/(site)/quakes/+page.server";

// The quake pages are public, so every call here comes from a signed-out reader.
const READER = null;

async function expectHttpError(action: unknown, status: number) {
  try {
    await action;
    throw new Error("expected handler to throw");
  } catch (caught) {
    expect(isHttpError(caught)).toBe(true);
    if (isHttpError(caught)) expect(caught.status).toBe(status);
  }
}

function answer(status: number, data?: unknown) {
  return { data, response: new Response(null, { status }) };
}

beforeEach(() => {
  vi.resetAllMocks();
  mocks.computeRequestConfig.mockReturnValue({ url: "https://compute.example", headers: {} });
});

describe("quake list", () => {
  it("returns the compute API's quakes", async () => {
    mocks.GET.mockResolvedValue(answer(200, { quakes: [{ number: 7 }] }));

    const page = await loadList({
      locals: { user: READER },
      fetch,
      url: new URL("https://web.example/quakes"),
    } as never);

    expect(page).toEqual({ quakes: [{ number: 7 }], page: 1, pages: 1 });
  });

  it("answers a page the list does not have with not found", async () => {
    mocks.GET.mockResolvedValue(answer(200, { quakes: [{ number: 7 }] }));

    await expectHttpError(
      loadList({
        locals: { user: READER },
        fetch,
        url: new URL("https://web.example/quakes?page=2"),
      } as never),
      404,
    );
  });

  it("reports storage down as unavailable", async () => {
    mocks.GET.mockResolvedValue(answer(503));

    await expectHttpError(
      loadList({
        locals: { user: READER },
        fetch,
        url: new URL("https://web.example/quakes"),
      } as never),
      503,
    );
  });
});

describe("quake page", () => {
  it("does not ask compute for a number that is not one", async () => {
    await expectHttpError(
      loadQuake({ locals: { user: READER }, fetch, params: { number: "7x" } } as never),
      404,
    );
    expect(mocks.GET).not.toHaveBeenCalled();
  });

  it("passes a missing quake on as not found", async () => {
    mocks.GET.mockResolvedValue(answer(404));

    await expectHttpError(
      loadQuake({ locals: { user: READER }, fetch, params: { number: "7" } } as never),
      404,
    );
    expect(mocks.GET).toHaveBeenCalledWith("/api/v1/quakes/{number}", {
      params: { path: { number: 7 } },
    });
  });

  it("turns any other refusal into a gateway error", async () => {
    mocks.GET.mockResolvedValue(answer(500));

    await expectHttpError(
      loadQuake({ locals: { user: READER }, fetch, params: { number: "7" } } as never),
      502,
    );
  });
});

describe("quake file", () => {
  function context(fetch: unknown, name = "pga.geojson") {
    return { locals: { user: READER }, fetch, params: { number: "7", name } };
  }

  it("streams the stored file", async () => {
    const fetch = vi
      .fn()
      .mockResolvedValueOnce(
        new Response(null, { status: 307, headers: { location: "http://storage/pga" } }),
      )
      .mockResolvedValueOnce(
        new Response("{}", { headers: { "content-type": "application/geo+json" } }),
      );

    const response = await getFile(context(fetch) as never);

    expect(await response.text()).toBe("{}");
    expect(fetch).toHaveBeenNthCalledWith(
      1,
      "https://compute.example/api/v1/quakes/7/files/pga.geojson",
      {
        headers: {},
        redirect: "manual",
      },
    );
  });

  it("encodes the file name into the compute path", async () => {
    const fetch = vi.fn().mockResolvedValue(new Response(null, { status: 404 }));

    await expectHttpError(getFile(context(fetch, "../index.json") as never), 404);
    expect(fetch.mock.calls[0][0]).toBe(
      "https://compute.example/api/v1/quakes/7/files/..%2Findex.json",
    );
  });
});
