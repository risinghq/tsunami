import { describe, expect, it } from "vitest";

import { grain, renderAscii, SWELL_PERIOD, swellAt, waveAt, waveShape } from "./ascii";

describe("ascii field", () => {
  it("prints the same text on every call", () => {
    expect(renderAscii(waveShape, 60, 20)).toBe(renderAscii(waveShape, 60, 20));
  });

  it("keeps grain within 0..1", () => {
    for (let column = 0; column < 40; column += 1) {
      for (let row = 0; row < 40; row += 1) {
        const value = grain(column, row);
        expect(value).toBeGreaterThanOrEqual(0);
        expect(value).toBeLessThanOrEqual(1);
      }
    }
  });

  it("returns one line per row and never overflows the columns", () => {
    const lines = renderAscii(waveShape, 50, 12).split("\n");

    expect(lines).toHaveLength(12);
    expect(Math.max(...lines.map((line) => line.length))).toBeLessThanOrEqual(50);
  });

  it("draws nothing for an empty shape and fills a solid one", () => {
    expect(renderAscii(() => 0, 10, 4).trim()).toBe("");
    expect(
      renderAscii(() => 1, 40, 10)
        .replaceAll("\n", "")
        .trim().length,
    ).toBeGreaterThan(300);
  });

  it("leaves the sky empty and the deep water dense", () => {
    const lines = renderAscii(waveShape, 80, 24).split("\n");
    const ink = (line: string) => line.replaceAll(" ", "").length;

    expect(ink(lines[0])).toBe(0);
    expect(ink(lines[23])).toBeGreaterThan(ink(lines[12]));
  });

  it("grows the wave as it travels toward the coast", () => {
    const ink = (travel: number) =>
      renderAscii(waveAt(travel), 80, 24).replaceAll(/\s/gu, "").length;

    expect(ink(0)).toBeLessThan(ink(0.5));
    expect(ink(0.5)).toBeLessThan(ink(1));
    expect(renderAscii(waveAt(1), 80, 24)).toBe(renderAscii(waveShape, 80, 24));
  });

  it("loops the swell with no seam at the period", () => {
    expect(renderAscii(swellAt(SWELL_PERIOD), 80, 24)).toBe(renderAscii(swellAt(0), 80, 24));
    expect(renderAscii(swellAt(-1), 80, 24)).toBe(renderAscii(swellAt(SWELL_PERIOD - 1), 80, 24));
  });

  it("carries the swell crest toward the coast and raises it on the way", () => {
    // The column where the water surface stands highest, and how high it stands.
    const peak = (seconds: number) => {
      const shape = swellAt(seconds);
      let best = { x: 0, top: 1 };
      for (let step = 0; step <= 200; step += 1) {
        const x = step / 200;
        let top = 0;
        while (top < 1 && shape(x, top) === 0) top += 0.005;
        if (top < best.top) best = { x, top };
      }
      return best;
    };
    // The tallest of the two crests at a quarter period apart.
    const early = peak(SWELL_PERIOD * 0.05);
    const late = peak(SWELL_PERIOD * 0.25);

    expect(late.x).toBeGreaterThan(early.x);
    expect(late.top).toBeLessThan(early.top);
  });

  it("throws spray above the water only while a crest breaks", () => {
    // Water is never thinner than 0.15, so a thinner cell is spray.
    const sprayCells = (seconds: number) => {
      const shape = swellAt(seconds);
      let count = 0;
      for (let x = 0; x <= 1; x += 0.01) {
        for (let y = 0; y <= 1; y += 0.01) {
          const density = shape(x, y);
          if (density > 0 && density < 0.15) count += 1;
        }
      }
      return count;
    };

    expect(sprayCells(SWELL_PERIOD * 0.8)).toBeGreaterThan(0);
    expect(sprayCells(SWELL_PERIOD * 0.25)).toBeGreaterThan(0);
    expect(sprayCells(SWELL_PERIOD * 0.05)).toBe(0);
  });

  it("raises the crest above the surrounding water", () => {
    expect(waveShape(0.7, 0.3)).toBeGreaterThan(0);
    expect(waveShape(0.4, 0.3)).toBe(0);
  });
});
