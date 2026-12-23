import { describe, expect, it } from "vitest";

import {
  formatCoordinates,
  formatDate,
  formatHeight,
  formatHeightRange,
  formatMeasure,
  formatWhen,
  formatWhenShort,
} from "./format";

describe("formatting", () => {
  it("writes sea levels in mm below 1 cm, cm below 1 m, then m", () => {
    expect([0.003, 0.0096, 0.42, 1.234].map(formatHeight)).toEqual([
      "3 mm",
      "1 cm",
      "42 cm",
      "1.23 m",
    ]);
  });

  it("writes a range of sea levels with each unit once", () => {
    expect(formatHeightRange(3.75, 5.08)).toBe("3.75–5.08 m");
    expect(formatHeightRange(0.42, 0.88)).toBe("42–88 cm");
    expect(formatHeightRange(0.8, 1.2)).toBe("0.80–1.20 m");
    expect(formatHeightRange(0.006, 0.02)).toBe("1–2 cm");
    expect(formatHeightRange(0.421, 0.424)).toBe("42 cm");
  });

  it("keeps a second decimal for a small area or distance", () => {
    expect([0.04, 9.994, 10, 123.45].map(formatMeasure)).toEqual(["0.04", "9.99", "10.0", "123.5"]);
  });

  it("writes coordinates with hemispheres", () => {
    expect(formatCoordinates(-20.5, -70.5)).toBe("20.5°S 70.5°O");
    expect(formatCoordinates(10, 140.25)).toBe("10.0°N 140.3°E");
  });

  it("describes recent times relative to now and old ones as dates", () => {
    const now = new Date("2026-10-09T20:00:00Z");

    expect(formatWhen(new Date("2026-10-09T15:00:00Z"), now)).toBe("hace 5 h");
    expect(formatWhen(new Date("2026-10-09T19:59:40Z"), now)).toBe("ahora");
    expect(formatWhen(new Date("2026-09-01T12:00:00Z"), now)).toMatch(/2026/u);
  });

  it("shortens an old time to its day where space is narrow", () => {
    const now = new Date("2026-10-09T20:00:00Z");

    expect(formatWhenShort(new Date("2026-10-09T15:00:00Z"), now)).toBe("hace 5 h");
    expect(formatWhenShort(new Date("2026-09-01T12:00:00Z"), now)).toMatch(/^1 set?p?\.?$/u);
  });

  it("writes a date in UTC without a time", () => {
    expect(formatDate(new Date("2026-10-01T23:30:00Z"))).toMatch(/^1 oct\.? 2026$/u);
  });
});
