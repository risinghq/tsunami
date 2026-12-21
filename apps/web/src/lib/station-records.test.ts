import { describe, expect, it } from "vitest";

import {
  chartAmplitude,
  firstReached,
  formatPeak,
  highestPeak,
  parseStationRecords,
  seriesPath,
} from "./station-records";

const CALLAO = {
  name: "Callao",
  lon: -77.17,
  lat: -12.07,
  cell: { lon: -77.18, lat: -12.07, depth: 12, distance: 900 },
  arrival: 1260,
  peak: 0.88,
  series: [0, 0.4, -0.2],
};

describe("parseStationRecords", () => {
  it("reads the worker's document", () => {
    const records = parseStationRecords({
      scenario: { mw: 8 },
      time: [0, 60, 120],
      stations: [{ ...CALLAO, range: [0.61, 0.88] }],
      skipped: ["Inland"],
    });
    expect(formatPeak(records.stations[0])).toBe("61–88 cm");
    expect(records.skipped).toEqual(["Inland"]);
  });

  it("reads a stored forecast from before the range existed", () => {
    const records = parseStationRecords({ time: [0, 60, 120], stations: [CALLAO] });
    expect(formatPeak(records.stations[0])).toBe("88 cm");
  });

  it("rejects a record whose length differs from the times", () => {
    expect(() => parseStationRecords({ time: [0, 60], stations: [CALLAO] })).toThrow(/Callao/u);
  });
});

describe("the stations a summary names", () => {
  const station = (name: string, arrival: number | null, peak: number) => ({
    ...CALLAO,
    name,
    arrival,
    peak,
    range: null,
  });

  it("are the first one reached and the highest one", () => {
    const stations = [
      station("Dry", null, 0.001),
      station("Late", 7200, 1.2),
      station("Early", 1260, 0.3),
    ];
    expect(firstReached(stations)?.name).toBe("Early");
    expect(highestPeak(stations)?.name).toBe("Late");
  });

  it("are missing when the wave reached none", () => {
    expect(firstReached([station("Dry", null, 0.001)])).toBeNull();
    expect(highestPeak([])).toBeNull();
  });
});

describe("seriesPath", () => {
  it("draws time to the right and sea level up from the middle", () => {
    const path = seriesPath([0, 60, 120], [0, 0.5, -0.5], {
      width: 120,
      height: 100,
      duration: 120,
      amplitude: 0.5,
    });
    expect(path).toBe("M0.0 50.0L60.0 0.0L120.0 100.0");
  });
});

describe("chartAmplitude", () => {
  it("rounds the largest swing up to 1, 2 or 5 of its decade", () => {
    expect(chartAmplitude([0, 0.88, -0.3])).toBe(1);
    expect(chartAmplitude([0, -1.3])).toBe(2);
    expect(chartAmplitude([0.03])).toBeCloseTo(0.05);
    expect(chartAmplitude([0])).toBeCloseTo(0.01);
  });
});
