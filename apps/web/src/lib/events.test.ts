import { describe, expect, it } from "vitest";

import { joinEvents } from "./events";
import type { ForecastSummary } from "./schema/forecast";
import type { Quake } from "./schema/quake";

function quake(number: number, origin: string, lat: number, lon: number): Quake {
  return {
    number,
    origin,
    lat,
    lon,
    magnitude: 6,
    depth: 30e3,
    files: [],
    stations: 0,
    records: 0,
  } as unknown as Quake;
}

function forecast(event: string, origin: string, lat: number, lon: number): ForecastSummary {
  return { event, origin, lat, lon, magnitude: 7 } as ForecastSummary;
}

const ids = (events: ReturnType<typeof joinEvents>) =>
  events.map((e) => [e.id, e.quake?.number ?? null, e.forecast?.event ?? null]);

describe("joinEvents", () => {
  it("joins a forecast to IGP's quake within 90 s and 150 km, under IGP's number", () => {
    const events = joinEvents(
      [quake(412, "2026-12-14T07:00:00Z", -12.3, -77.4)],
      [forecast("us7000ab", "2026-12-14T07:00:40Z", -12.9, -77.9)],
    );
    expect(ids(events)).toEqual([["412", 412, "us7000ab"]]);
  });

  it("keeps a forecast apart when the quake is too far in time or place", () => {
    const events = joinEvents(
      [quake(1, "2026-12-14T07:00:00Z", -12, -77), quake(2, "2026-12-14T08:00:00Z", -5, -81)],
      [
        forecast("late", "2026-12-14T07:02:00Z", -12, -77),
        forecast("far", "2026-12-14T08:00:00Z", -12, -77),
      ],
    );
    expect(ids(events)).toEqual([
      ["2", 2, null],
      ["far", null, "far"],
      ["late", null, "late"],
      ["1", 1, null],
    ]);
  });

  it("gives each quake to one forecast, the one closest in time", () => {
    const events = joinEvents(
      [quake(7, "2026-12-14T07:00:00Z", -12, -77)],
      [
        forecast("usa", "2026-12-14T07:01:00Z", -12, -77),
        forecast("usb", "2026-12-14T07:00:10Z", -12, -77),
      ],
    );
    expect(ids(events)).toEqual([
      ["usa", null, "usa"],
      ["7", 7, "usb"],
    ]);
  });
});
