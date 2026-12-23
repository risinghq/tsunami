import { describe, expect, it } from "vitest";

import { isLand, kilometresBetween, seaView, toPixels, toPlace } from "./pacific";

describe("isLand", () => {
  it.each([
    ["Huancayo", -12.07, -75.2],
    ["La Paz", -16.5, -68.15],
    ["Brasilia", -15.8, -47.9],
  ])("finds %s on land", (_, lat, lon) => {
    expect(isLand({ lat, lon })).toBe(true);
  });

  it.each([
    ["the source of Pisco 2007", -13.386, -76.603],
    ["the source of Iquique 2014", -19.6097, -70.7691],
    ["the open Pacific", -20, -120],
    ["beyond the grid", -20, 170],
    ["north of the grid", 60, -150],
  ])("finds %s at sea", (_, lat, lon) => {
    expect(isLand({ lat, lon })).toBe(false);
  });
});

describe("kilometresBetween", () => {
  it("measures along the great circle", () => {
    const callao = { lat: -12.05, lon: -77.15 };
    const valparaiso = { lat: -33.03, lon: -71.63 };
    expect(kilometresBetween(callao, valparaiso)).toBeCloseTo(2396, -1);
    expect(kilometresBetween(callao, callao)).toBe(0);
  });
});

describe("seaView", () => {
  const view = seaView(420, { north: 4, south: -38, lon: -70, x: 600 });

  it("fits the parallels in the height and holds the meridian in place", () => {
    expect(toPixels(view, { lat: 4, lon: -70 })).toEqual({ x: 600, y: 0 });
    expect(toPixels(view, { lat: -38, lon: -70 }).y).toBeCloseTo(420);
  });

  it("finds the place under a pixel", () => {
    const { x, y } = toPixels(view, { lat: -13.4, lon: -76.6 });
    const place = toPlace(view, x, y);
    expect(place.lat).toBeCloseTo(-13.4);
    expect(place.lon).toBeCloseTo(-76.6);
  });
});
