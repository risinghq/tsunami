import { describe, expect, it } from "vitest";

import { faultOf, upliftAt } from "./fault.js";

describe("the uplift over a fault", () => {
  // From packages/tsunami: okada() over a fault with a rake of 90 degrees, at these km up-dip.
  const UPDIP = [-90, -30, 0, 30, 90];

  it.each([
    [8, 39, 20, [-0.18288, -0.12525, 0.5211, 1.00706, 0.06962]],
    [9, 60, 45, [0.44126, 3.02585, 4.6317, 6.12152, -1.00417]],
    [7, 10, 5, [-0.00062, -0.0644, 0.03454, 0.04925, 0.00089]],
  ])(
    "matches the forecast model for Mw %d at %d km, dipping %d degrees",
    (mw, depth, dip, model) => {
      const fault = faultOf(mw, depth, dip);
      for (const [index, updip] of UPDIP.entries()) {
        expect(upliftAt(fault, updip)).toBeCloseTo(model[index], 4);
      }
    },
  );

  it("lowers a fault that would reach the sea floor", () => {
    const fault = faultOf(9, 5, 30);
    expect(fault.depth - (fault.width / 2) * 0.5).toBeCloseTo(1, 6);
  });
});
