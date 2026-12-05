import { describe, expect, it } from "vitest";

import { parseTides, stationLevel, type StationTide } from "./tides";

const TIDE: StationTide = {
  name: "Callao",
  gauge: "call",
  mhw: 0.42,
  series: [-0.2, -0.1, 0],
  levels: {
    predicted: { arrival: -0.1, highest: 0.4 },
    mhw: { arrival: 0.42, highest: 0.92 },
  },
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

  it("rejects a station without both levels", () => {
    const station = { ...TIDE, levels: { predicted: TIDE.levels.predicted } };
    expect(() => parseTides({ origin: "2026-10-09T09:30:00Z", stations: [station] }, 3)).toThrow(
      /incomplete/u,
    );
  });
});

describe("stationLevel", () => {
  it("takes the predicted tide for the event", () => {
    expect(stationLevel(TIDE, "predicted")).toEqual({
      arrival: -0.1,
      highest: 0.4,
      tide: [-0.2, -0.1, 0],
    });
  });

  it("puts the wave on mean high water for planning", () => {
    expect(stationLevel(TIDE, "mhw")).toEqual({
      arrival: 0.42,
      highest: 0.92,
      tide: [0.42, 0.42, 0.42],
    });
  });
});
