import { describe, expect, it } from "vitest";

import type { StationRecord } from "./station-records";
import { parseTides, stationLevel, type StationTide } from "./tides";

const RECORD: StationRecord = {
  name: "Callao",
  lon: -77.2,
  lat: -12.1,
  cell: { lon: -77.25, lat: -12.1, depth: 12, distance: 4.1 },
  arrival: 60,
  peak: 0.5,
  series: [0, 0.5, -0.2],
};

const TIDE: StationTide = {
  name: "Callao",
  gauge: "call",
  mhw: 0.42,
  arrival: -0.1,
  highest: 0.4,
  series: [-0.2, -0.1, 0],
};

describe("parseTides", () => {
  it("reads a tide per station", () => {
    const tides = parseTides({ origin: "2026-10-09T09:30:00Z", stations: [TIDE] }, 3);
    expect(tides.stations[0]).toEqual(TIDE);
  });

  it("rejects a tide that does not cover the record's times", () => {
    expect(() => parseTides({ origin: "2026-10-09T09:30:00Z", stations: [TIDE] }, 4)).toThrow(
      /Callao/u,
    );
  });

  it("rejects a document without the origin", () => {
    expect(() => parseTides({ stations: [] }, 3)).toThrow(/incomplete/u);
  });
});

describe("stationLevel", () => {
  it("takes the predicted tide for the event", () => {
    expect(stationLevel(RECORD, TIDE, "predicted")).toEqual({
      tideAtArrival: -0.1,
      highest: 0.4,
      tide: [-0.2, -0.1, 0],
    });
  });

  it("puts the wave on mean high water for planning", () => {
    const level = stationLevel(RECORD, TIDE, "mhw");
    expect(level.tideAtArrival).toBe(0.42);
    expect(level.highest).toBeCloseTo(0.92);
    expect(level.tide).toEqual([0.42, 0.42, 0.42]);
  });

  it("gives no tide at arrival where the wave never came", () => {
    const level = stationLevel({ ...RECORD, arrival: null }, { ...TIDE, arrival: null }, "mhw");
    expect(level.tideAtArrival).toBeNull();
  });
});
