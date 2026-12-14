import { isHttpError } from "@sveltejs/kit";
import { beforeEach, describe, expect, it, vi } from "vitest";

const mocks = vi.hoisted(() => ({ limit: vi.fn(), estimate: vi.fn() }));

vi.mock("cloudflare:workers", () => ({ env: { ESTIMATE_LIMIT: { limit: mocks.limit } } }));
// It reads the model's files through SvelteKit; estimate.test.ts covers its answers.
vi.mock("#lib/server/estimate/index.js", () => ({ estimate: mocks.estimate }));

import { POST } from "./+server";

const VALID = {
  magnitude: 8.1,
  depth: 20,
  latitude: -12.1,
  longitude: -77.2,
  datetime: "2026-10-09T14:30",
};

function call(body: unknown, user: unknown = { id: "user-1" }, address = "192.0.2.1") {
  return POST({
    request: new Request("https://web.example/api/calculations", {
      method: "POST",
      body: typeof body === "string" ? body : JSON.stringify(body),
    }),
    locals: { user },
    getClientAddress: () => address,
  } as never);
}

async function statusOf(run: ReturnType<typeof call>) {
  try {
    await run;
  } catch (caught) {
    if (isHttpError(caught)) return caught.status;
    throw caught;
  }
  throw new Error("expected an HTTP error");
}

describe("estimate endpoint", () => {
  beforeEach(() => {
    vi.resetAllMocks();
    mocks.estimate.mockResolvedValue({ calculation: {}, travel_times: {} });
  });

  it("estimates the form's earthquake, with its date and time read as UTC", async () => {
    const response = await call(VALID);

    expect(response.status).toBe(200);
    expect(mocks.estimate).toHaveBeenCalledWith({
      Mw: 8.1,
      h: 20,
      lat0: -12.1,
      lon0: -77.2,
      origin: "2026-10-09T14:30:00Z",
    });
  });

  it("refuses a source outside the model domain", async () => {
    expect(await statusOf(call({ ...VALID, longitude: 10 }))).toBe(400);
  });

  it("refuses a timestamp that names no real moment", async () => {
    const statuses = await Promise.all(
      ["2026-99-99T99:99", "2026-02-31T10:00"].map((datetime) =>
        statusOf(call({ ...VALID, datetime })),
      ),
    );
    expect(statuses).toEqual([400, 400]);
  });

  it("refuses a body that is not JSON", async () => {
    expect(await statusOf(call("not json"))).toBe(400);
  });

  it("limits visitors by address, and members not at all", async () => {
    mocks.limit.mockImplementation(({ key }: { key: string }) =>
      Promise.resolve({ success: key !== "198.51.100.7" }),
    );

    expect((await call(VALID, null, "198.51.100.8")).status).toBe(200);
    expect(await statusOf(call(VALID, null, "198.51.100.7"))).toBe(429);
    expect((await call(VALID, { id: "user-1" }, "198.51.100.7")).status).toBe(200);
  });
});
