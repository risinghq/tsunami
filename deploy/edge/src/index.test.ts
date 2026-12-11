import { describe, expect, it } from "vitest";

import worker from "./index.ts";

describe("edge Worker", () => {
  it("forwards the public host and request headers to the web binding", async () => {
    let forwarded: Request | undefined;
    const response = await worker.fetch(
      new Request("https://tsunami.rising.sh/calculations?id=1", {
        headers: { "cf-connecting-ip": "203.0.113.7" },
      }),
      {
        WEB: {
          fetch(request) {
            forwarded = new Request(request);
            return Promise.resolve(new Response("ok"));
          },
          connect() {
            throw new Error("connect is not used by this test");
          },
        },
      },
    );

    expect(response.status).toBe(200);
    expect(forwarded?.url).toBe("http://tsunami.rising.sh/calculations?id=1");
    expect(forwarded?.headers.get("x-forwarded-for")).toBe("203.0.113.7");
    expect(forwarded?.headers.get("x-forwarded-proto")).toBe("https");
  });

  it("answers 503 with a retry while the web container is down", async () => {
    const response = await worker.fetch(
      new Request("https://tsunami.rising.sh/simulations"),
      {
        WEB: {
          fetch() {
            return Promise.reject(new Error("connection refused"));
          },
          connect() {
            throw new Error("connect is not used by this test");
          },
        },
      },
    );

    expect(response.status).toBe(503);
    expect(response.headers.get("retry-after")).toBe("5");
    expect(response.headers.get("cache-control")).toBe("no-store");
    expect(await response.text()).toContain("se recarga sola");
  });
});
