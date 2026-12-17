import { describe, expect, it } from "vitest";

import { mapPoints, STATIONS } from "./stations";

describe("mapPoints", () => {
  it("marks every station, then a run's own points drawn apart", () => {
    const own = { name: "Pacocha", lat: -17.6, lon: -71.4 };
    const points = mapPoints([own]);
    expect(points.slice(0, STATIONS.length)).toEqual(STATIONS);
    expect(points.slice(STATIONS.length)).toEqual([{ ...own, own: true }]);
    expect(mapPoints()).toEqual(STATIONS);
  });
});
