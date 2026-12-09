import type { Quake } from "@tsdhn/api-client";
import { describe, expect, it } from "vitest";

import {
  canSimulate,
  defaultEarthquake,
  earthquakeFromInput,
  earthquakeFromParams,
  earthquakeFromQuake,
  earthquakeParams,
  earthquakeSchema,
  toEarthquakeInput,
} from "./earthquake";

const valid = {
  magnitude: 8.0,
  depth: 12,
  latitude: -20.5,
  longitude: -70.5,
  datetime: "2026-08-30T23:45",
};

function errorsOf(overrides: Partial<typeof valid>): string[] {
  const result = earthquakeSchema.safeParse({ ...valid, ...overrides });
  return result.success ? [] : result.error.issues.map((issue) => issue.message);
}

describe("earthquake input", () => {
  it("reads the zone-less form timestamp as UTC", () => {
    const input = toEarthquakeInput({ ...valid, datetime: "2026-08-31T23:45" });

    expect(input).toEqual({
      Mw: 8.0,
      h: 12,
      lat0: -20.5,
      lon0: -70.5,
      origin: "2026-08-31T23:45:00Z",
    });
  });

  it("gives the same UTC fields in every host time zone", () => {
    const original = process.env.TZ;
    try {
      const results = ["America/Lima", "Asia/Tokyo"].map((zone) => {
        process.env.TZ = zone;
        return toEarthquakeInput({ ...valid, datetime: "2026-08-31T23:45" });
      });
      expect(results[0]).toEqual(results[1]);
    } finally {
      process.env.TZ = original;
    }
  });

  it("accepts a source inside the model domain", () => {
    expect(errorsOf({})).toEqual([]);
    expect(errorsOf({ longitude: 150 })).toEqual([]);
  });

  it("rejects a magnitude below the model minimum", () => {
    expect(errorsOf({ magnitude: 6.4 })).toEqual(["La magnitud mínima es 6.5 Mw"]);
  });

  it("rejects points outside the Pacific grid with a reason", () => {
    expect(errorsOf({ latitude: 70 })[0]).toMatch(/Fuera del dominio/u);
    expect(errorsOf({ longitude: 10 })[0]).toMatch(/Pacífico/u);
  });

  it("asks for a missing number instead of reporting a type error", () => {
    expect(errorsOf({ magnitude: null as never })).toEqual(["Indique la magnitud"]);
  });

  it("shows an example when the text is not a number", () => {
    expect(errorsOf({ depth: Number.NaN })).toEqual([
      "Escriba la profundidad como número, por ejemplo 10",
    ]);
  });

  it("uses the request time as the default event time", () => {
    const now = new Date("2026-10-09T23:52:41Z");
    expect(defaultEarthquake(now).datetime).toBe("2026-10-09T23:52");
  });

  it("rejects timestamps that name no real moment", () => {
    const message = ["Indique la fecha y hora del evento"];
    for (const datetime of [
      "2026-99-99T99:99",
      "2026-02-31T10:00",
      "2026-10-09T24:00",
      "2026-10-09T10:60",
      "2026-10-09",
      "2026-10-09T10:00junk",
      "",
    ]) {
      expect(errorsOf({ datetime })).toEqual(message);
    }
  });

  it("accepts a real timestamp, with or without seconds", () => {
    expect(errorsOf({ datetime: "2024-02-29T00:00" })).toEqual([]);
    expect(errorsOf({ datetime: "2026-10-09T10:30:15" })).toEqual([]);
  });

  describe("repeating a stored source", () => {
    const stored = { Mw: 8.4, h: 25, lat0: -17.6, lon0: -71.9, origin: "2025-12-31T23:30:00Z" };

    it("keeps the source and the event's UTC time", () => {
      expect(earthquakeFromInput(stored)).toEqual({
        magnitude: 8.4,
        depth: 25,
        latitude: -17.6,
        longitude: -71.9,
        datetime: "2025-12-31T23:30",
      });
    });

    it("gives back the input it was built from", () => {
      const form = earthquakeFromInput(stored);
      expect(earthquakeSchema.safeParse(form).success).toBe(true);
      expect(toEarthquakeInput(form)).toEqual(stored);
    });
  });

  describe("starting from an IGP quake report", () => {
    const report = (overrides: Partial<Quake>) =>
      ({
        magnitude: 7.0,
        depth: 35_400,
        lat: -15.6,
        lon: -75.2,
        origin: "2026-11-02T08:14:37Z",
        ...overrides,
      }) as Quake;

    it("fills the form in km and to the minute", () => {
      expect(earthquakeFromQuake(report({}))).toEqual({
        magnitude: 7.0,
        depth: 35,
        latitude: -15.6,
        longitude: -75.2,
        datetime: "2026-11-02T08:14",
      });
    });

    it("offers a simulation only for a source the model accepts", () => {
      expect(canSimulate(earthquakeFromQuake(report({})))).toBe(true);
      expect(canSimulate(earthquakeFromQuake(report({ magnitude: 4.8 })))).toBe(false);
      expect(canSimulate(earthquakeFromQuake(report({ lon: -40 })))).toBe(false);
    });
  });
});

describe("a source in a link", () => {
  it("survives the trip through the query string", () => {
    expect(earthquakeFromParams(earthquakeParams(valid))).toEqual(valid);
  });

  it("is refused when a value is missing, blank or out of the model's range", () => {
    const cases: Record<string, string> = {
      missing: "mw=8&depth=12&lat=-20.5&lon=-70.5",
      blank: "mw=&depth=12&lat=-20.5&lon=-70.5&origin=2026-08-30T23:45",
      weak: "mw=5&depth=12&lat=-20.5&lon=-70.5&origin=2026-08-30T23:45",
      atlantic: "mw=8&depth=12&lat=-20.5&lon=-40&origin=2026-08-30T23:45",
      text: "mw=ocho&depth=12&lat=-20.5&lon=-70.5&origin=2026-08-30T23:45",
    };
    for (const [name, query] of Object.entries(cases)) {
      expect(earthquakeFromParams(new URLSearchParams(query)), name).toBeNull();
    }
  });
});
