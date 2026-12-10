import { isHttpError } from "@sveltejs/kit";
import { beforeEach, describe, expect, it, vi } from "vitest";

const mocks = vi.hoisted(() => ({ computeRequestConfig: vi.fn(), GET: vi.fn() }));

vi.mock("#lib/server/compute-api.js", () => ({
  computeRequestConfig: mocks.computeRequestConfig,
  computeClient: () => ({ GET: mocks.GET }),
}));
import { load as loadForecast } from "../../routes/(site)/forecasts/[event]/+page.server";
import { GET as getFile } from "../../routes/(site)/forecasts/[event]/files/[name]/+server";
import { load as loadList } from "../../routes/(site)/forecasts/+page.server";

// The forecast pages are public, so every call here comes from a signed-out reader.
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

describe("forecast list", () => {
  it("returns the compute API's forecasts", async () => {
    mocks.GET.mockResolvedValue(answer(200, { forecasts: [{ event: "us6000uee5" }] }));

    const page = await loadList({ locals: { user: READER }, fetch } as never);

    expect(page).toEqual({ forecasts: [{ event: "us6000uee5" }] });
  });

  it("reports storage down as unavailable", async () => {
    mocks.GET.mockResolvedValue(answer(503));

    await expectHttpError(loadList({ locals: { user: READER }, fetch } as never), 503);
  });
});

describe("forecast page", () => {
  function context(event: string) {
    return { locals: { user: READER }, fetch, params: { event } };
  }

  it("does not ask compute for an id USGS would not issue", async () => {
    await expectHttpError(loadForecast(context("../index") as never), 404);
    expect(mocks.GET).not.toHaveBeenCalled();
  });

  it("passes a missing forecast on as not found", async () => {
    mocks.GET.mockResolvedValue(answer(404));

    await expectHttpError(loadForecast(context("us6000uee5") as never), 404);
    expect(mocks.GET).toHaveBeenCalledWith("/api/v1/forecasts/{event}", {
      params: { path: { event: "us6000uee5" } },
    });
  });

  it("turns any other refusal into a gateway error", async () => {
    mocks.GET.mockResolvedValue(answer(500));

    await expectHttpError(loadForecast(context("us6000uee5") as never), 502);
  });
});

describe("forecast file", () => {
  function context(fetch: unknown, name = "max_height_grid") {
    return { locals: { user: READER }, fetch, params: { event: "us6000uee5", name } };
  }

  it("sends the browser to the stored file", async () => {
    const fetch = vi
      .fn()
      .mockResolvedValueOnce(
        new Response(null, { status: 307, headers: { location: "https://storage.example/grid" } }),
      );

    const response = await getFile(context(fetch) as never);

    expect(response.status).toBe(302);
    expect(response.headers.get("location")).toBe("https://storage.example/grid");
    expect(fetch).toHaveBeenCalledExactlyOnceWith(
      "https://compute.example/api/v1/forecasts/us6000uee5/files/max_height_grid",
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
      "https://compute.example/api/v1/forecasts/us6000uee5/files/..%2Findex.json",
    );
  });
});
