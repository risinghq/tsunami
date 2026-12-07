import { describe, expect, it } from "vitest";

import { finalFrame, heroArrivals, runFrame, runLength } from "./hero-run";

describe("hero run replay", () => {
  const rows = 6;

  it("starts at the rupture with no wave and no ports", () => {
    const frame = runFrame(0, rows);
    expect(frame.stage).toBe(0);
    expect(frame.travel).toBe(0);
    expect(frame.rows.every((row) => !row.shown)).toBe(true);
  });

  it("propagates the wave before the first port lands", () => {
    const frame = runFrame(1800, rows);
    expect(frame.stage).toBe(1);
    expect(frame.travel).toBeGreaterThan(0);
    expect(frame.travel).toBeLessThan(1);
    expect(frame.rows[0].shown).toBe(false);
  });

  it("reveals ports in order and flashes each count when it lands", () => {
    const frame = runFrame(2300 + 450 + 10, rows);
    expect(frame.rows[0]).toEqual({ shown: true, count: 1, flash: true });
    expect(frame.rows[1].shown).toBe(true);
    expect(frame.rows[1].count).toBeLessThan(1);
    expect(frame.rows[rows - 1].shown).toBe(false);
  });

  it("only reads as finished once the last port has counted", () => {
    const lastLands = runLength(rows) - 800;
    expect(runFrame(lastLands - 1, rows).stage).toBe(1);
    expect(runFrame(lastLands, rows).stage).toBe(2);
  });

  it("rests on every port shown, counted and calm", () => {
    const frame = finalFrame(rows);
    expect(frame.stage).toBe(2);
    expect(frame.travel).toBe(1);
    expect(frame.rows.every((row) => row.shown && row.count === 1 && !row.flash)).toBe(true);
  });

  it("replays the real run, nearest port first", () => {
    expect(heroArrivals).toHaveLength(17);
    expect(heroArrivals[0]).toMatchObject({ port: "Callao", minutes: 16 });
    expect(heroArrivals.at(-1)).toMatchObject({ port: "La Cruz", minutes: 91 });
  });
});
