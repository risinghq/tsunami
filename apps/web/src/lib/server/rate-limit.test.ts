import { describe, expect, it } from "vitest";

import { createRateLimiter } from "./rate-limit";

describe("rate limiter", () => {
  it("allows the limit per key within a window and refuses the next call", () => {
    let at = 0;
    const allow = createRateLimiter({ limit: 2, windowMs: 1000, now: () => at });

    expect([allow("a"), allow("a"), allow("a")]).toEqual([true, true, false]);
    expect(allow("b")).toBe(true);

    at = 999;
    expect(allow("a")).toBe(false);
    at = 1000;
    expect(allow("a")).toBe(true);
  });
});
