import { beforeEach, describe, expect, it, vi } from "vitest";

const mocks = vi.hoisted(() => ({ run: vi.fn() }));

vi.mock("#lib/server/db/index.js", () => ({ db: { run: mocks.run } }));
import { GET } from "./+server";

describe("health route", () => {
  beforeEach(() => {
    vi.resetAllMocks();
  });

  it("reports healthy when the database answers", async () => {
    mocks.run.mockResolvedValue({ success: true });

    const response = await GET({} as never);

    expect(response.status).toBe(200);
    expect(await response.json()).toEqual({ status: "healthy", database_connected: true });
  });

  it("answers 503 when the database does not", async () => {
    mocks.run.mockRejectedValue(new Error("D1_ERROR"));

    const response = await GET({} as never);

    expect(response.status).toBe(503);
    expect(await response.json()).toEqual({ status: "degraded", database_connected: false });
  });
});
