import { describe, expect, it } from "vitest";

import { RIPPLE_LIFE, RIPPLE_SPEED, cellLight, liveRipples } from "./wavefront";

const ripple = { x: 0, y: 0, born: 0 };

describe("wavefront", () => {
  it("lights a cell when the ring front reaches it and not before", () => {
    const at = 1;
    const front = at * RIPPLE_SPEED;
    expect(cellLight(front, 0, [ripple], at)).toBeGreaterThan(0.6);
    expect(cellLight(front + 100, 0, [ripple], at)).toBe(0);
    expect(cellLight(front - 200, 0, [ripple], at)).toBeLessThan(0.01);
  });

  it("dims a ring as it ages and drops it after its life", () => {
    const early = cellLight(0.5 * RIPPLE_SPEED, 0, [ripple], 0.5);
    const late = cellLight(2.5 * RIPPLE_SPEED, 0, [ripple], 2.5);
    expect(late).toBeLessThan(early);
    expect(liveRipples([ripple], RIPPLE_LIFE + 0.1)).toEqual([]);
  });

  it("takes the brightest of overlapping rings", () => {
    const second = { x: 400, y: 0, born: 0 };
    const both = cellLight(RIPPLE_SPEED, 0, [ripple, second], 1);
    expect(both).toBe(
      Math.max(cellLight(RIPPLE_SPEED, 0, [ripple], 1), cellLight(RIPPLE_SPEED, 0, [second], 1)),
    );
  });
});
