import { isHttpError } from "@sveltejs/kit";
import { describe, expect, it, vi } from "vitest";

vi.mock("$app/env/private", () => ({ COMPUTE_API_URL: "http://api:8000/" }));

import { GET, POST } from "./+server";

type Handler = typeof GET;

function call(handler: Handler, path: string, init: RequestInit = {}, search = "") {
  const upstream = vi
    .fn()
    .mockResolvedValue(
      Response.json({ ok: true }, { status: 201, headers: { "set-cookie": "leak=1" } }),
    );
  const request = new Request(`https://web.example/api/worker/${path}${search}`, init);
  const run = handler({
    params: { path },
    request,
    url: new URL(request.url),
    fetch: upstream,
  } as never);
  return { run, upstream };
}

describe("worker pass-through", () => {
  it("forwards a worker's call to the compute API with only its token and body type", async () => {
    const { run, upstream } = call(POST, "enroll", {
      method: "POST",
      body: JSON.stringify({ code: "tse_x", name: "gpu-01" }),
      headers: {
        authorization: "Bearer tsw_token",
        "content-type": "application/json",
        cookie: "session=browser",
      },
    });

    const response = await run;

    const [target, init] = upstream.mock.calls[0] as [string, RequestInit];
    expect(target).toBe("http://api:8000/api/v1/worker/enroll");
    const sent = new Headers(init.headers);
    expect([...sent.keys()].toSorted()).toEqual(["authorization", "content-type"]);
    expect(sent.get("authorization")).toBe("Bearer tsw_token");
    expect(new TextDecoder().decode(init.body as ArrayBuffer)).toContain("gpu-01");

    expect(response.status).toBe(201);
    expect(response.headers.get("set-cookie")).toBeNull();
    expect(response.headers.get("cache-control")).toBe("no-store");
    expect(await response.json()).toEqual({ ok: true });
  });

  it("keeps the query string on a GET and sends no body", async () => {
    const { run, upstream } = call(GET, "jobs/claim", {}, "?wait=30");

    await run;

    const [target, init] = upstream.mock.calls[0] as [string, RequestInit];
    expect(target).toBe("http://api:8000/api/v1/worker/jobs/claim?wait=30");
    expect(init.body).toBeUndefined();
  });

  it.each(["../admin/overview", "me/..", "Me", "a//b"])(
    "refuses %j, which could leave the worker routes",
    async (path) => {
      const { run, upstream } = call(GET, path);

      const caught: unknown = await Promise.resolve(run).then(
        () => null,
        (error: unknown) => error,
      );

      expect(isHttpError(caught) && caught.status).toBe(404);
      expect(upstream).not.toHaveBeenCalled();
    },
  );
});
