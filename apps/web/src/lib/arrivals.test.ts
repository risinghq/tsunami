import { describe, expect, it } from "vitest";

import { formatDuration, portArrivals } from "./arrivals";

const travel = {
  arrival_times: {
    "La Cruz": "2026-10-23T02:56:00Z",
    Arica: "2026-10-23T00:19:00Z",
    Callao: "2026-10-23T01:41:00Z",
  },
  distances: { "La Cruz": 2170.3, Arica: 225.8 },
};

describe("port arrivals", () => {
  it("orders ports by arrival and measures time from the earthquake", () => {
    const rows = portArrivals(travel, "2026-10-23T00:00:00Z");

    expect(rows.map((row) => row.port)).toEqual(["Arica", "Callao", "La Cruz"]);
    expect(rows.map((row) => row.minutes)).toEqual([19, 101, 176]);
    expect(rows[0]).toMatchObject({ clock: "00:19", daysLater: 0, distanceKm: 225.8 });
    expect(rows[1].distanceKm).toBeNull();
  });

  it("counts the UTC days a wave crosses, across months and years", () => {
    const at = (arrival: string, origin: string) =>
      portArrivals({ arrival_times: { Ilo: arrival }, distances: {} }, origin)[0];

    expect(at("2026-10-24T00:28:00Z", "2026-10-23T23:30:00Z")).toMatchObject({
      minutes: 58,
      daysLater: 1,
    });
    expect(at("2026-11-01T00:28:00Z", "2026-10-31T23:00:00Z")).toMatchObject({
      minutes: 88,
      daysLater: 1,
    });
    expect(at("2027-01-01T00:10:00Z", "2026-12-31T23:50:00Z")).toMatchObject({
      clock: "00:10",
      daysLater: 1,
    });
    expect(at("2026-10-25T01:00:00Z", "2026-10-23T22:00:00Z").daysLater).toBe(2);
  });
});

describe("duration", () => {
  it("reads in minutes, whole hours, or both", () => {
    expect(formatDuration(19)).toBe("19 min");
    expect(formatDuration(120)).toBe("2 h");
    expect(formatDuration(176)).toBe("2 h 56 min");
  });
});
