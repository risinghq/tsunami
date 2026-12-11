import { describe, expect, it } from "vitest";

import {
  ARRIVAL_RAMP,
  colorAt,
  gridCorners,
  gridMax,
  type Grid,
  gridQuantile,
  HEIGHT_RAMP,
  mercatorRows,
  paintGrid,
  parseGrid,
  rampGradient,
  valueAt,
} from "./forecast-grid";
import {
  frameTop,
  frameValueAt,
  paintFrame,
  topMetres,
  parseFrames,
  parseFramesHeader,
  SURFACE_RAMP,
} from "./surface-frames";

const NODATA = 65535;

// Three columns at 280, 281 and 282 E, three rows at 0, 1 and 2 S. The
// north-east cell is land.
const HEADER = {
  west: 280,
  east: 282,
  south: -2,
  north: 0,
  width: 3,
  height: 3,
  scale: 0.01,
  nodata: NODATA,
  unit: "m",
  order: "rows from north to south",
};
const VALUES = [10, 20, NODATA, 30, 40, 50, 60, 70, 80];

function bytes(values: number[]): ArrayBuffer {
  return new Uint16Array(values).buffer;
}

const grid = parseGrid(HEADER, bytes(VALUES));

describe("parseGrid", () => {
  it("rejects a file whose size differs from its header", () => {
    expect(() => parseGrid(HEADER, bytes(VALUES.slice(1)))).toThrow(/does not match/u);
  });

  it("rejects a header without a unit", () => {
    expect(() => parseGrid({ ...HEADER, unit: undefined }, bytes(VALUES))).toThrow(/incomplete/u);
  });
});

describe("valueAt", () => {
  it("reads the nearest cell in metres on either longitude convention", () => {
    expect(valueAt(grid, -80, 0)).toBeCloseTo(0.1);
    expect(valueAt(grid, 280.4, -0.4)).toBeCloseTo(0.1);
    expect(valueAt(grid, -78.4, -1.6)).toBeCloseTo(0.8);
    expect(valueAt(grid, -78.6, -1.6)).toBeCloseTo(0.7);
  });

  it("gives null on land and off the grid", () => {
    expect(valueAt(grid, -78, 0)).toBeNull();
    expect(valueAt(grid, -77, -1)).toBeNull();
    expect(valueAt(grid, -80, 1)).toBeNull();
  });
});

describe("gridCorners", () => {
  it("puts the image edges half a cell outside the centres, west of the antimeridian", () => {
    expect(gridCorners(grid.header)).toEqual([
      [-80.5, 0.5],
      [-77.5, 0.5],
      [-77.5, -2.5],
      [-80.5, -2.5],
    ]);
  });

  it.each([
    ["centred on the antimeridian", 179, 181, [-181.5, -178.5]],
    ["across the Pacific in 0..360 longitudes", 128, 292, [-232.5, -67.5]],
  ])("keeps the centre of a grid %s inside the world", (_, west, east, expected) => {
    const [[w], [e]] = gridCorners({ ...grid.header, west, east, width: east - west + 1 });
    expect([w, e]).toEqual(expected);
    expect((w + e) / 2).toBeGreaterThanOrEqual(-180);
    expect((w + e) / 2).toBeLessThan(180);
  });
});

describe("scale statistics", () => {
  it("skips land in the maximum and the quantiles", () => {
    expect(gridMax(grid)).toBeCloseTo(0.8);
    expect(gridQuantile(grid, 0.5)).toBeCloseTo(0.4);
    expect(gridQuantile(grid, 1)).toBeCloseTo(0.8);
  });
});

describe("colours", () => {
  it("runs from the first stop to the last", () => {
    expect(colorAt(HEIGHT_RAMP, 0)).toEqual(HEIGHT_RAMP.stops[0]);
    expect(colorAt(HEIGHT_RAMP, 1)).toEqual(HEIGHT_RAMP.stops.at(-1));
    expect(colorAt(HEIGHT_RAMP, 2)).toEqual(HEIGHT_RAMP.stops.at(-1));
  });

  it("blends halfway between two stops", () => {
    const [a, b] = HEIGHT_RAMP.stops;
    expect(colorAt(HEIGHT_RAMP, 0.125)).toEqual(
      [0, 1, 2].map((i) => Math.round((a[i] + b[i]) / 2)),
    );
  });

  it("writes the ramp as a CSS gradient", () => {
    expect(rampGradient(ARRIVAL_RAMP)).toMatch(
      /^linear-gradient\(to right, rgb\(73 0 106\) 0%,.* 100%\)$/u,
    );
  });
});

const pixel = (pixels: Uint8ClampedArray, i: number) => [...pixels.slice(i * 4, i * 4 + 4)];

describe("frames", () => {
  // Two frames of the 2×2 grid at 280..281 E, 0..1 S. The north-east cell is land.
  const header = parseFramesHeader({
    west: 280,
    east: 281,
    south: -1,
    north: 0,
    width: 2,
    height: 2,
    count: 2,
    time: [0, 300],
    scale: 4,
    nodata: -128,
  });
  const frames = parseFrames(header!, new Int8Array([0, -128, 0, 0, 127, -128, -64, 0]).buffer);

  it("rejects times that do not match the count, and bytes that do not match the header", () => {
    expect(parseFramesHeader({ ...header, time: [0] })).toBeNull();
    expect(() => parseFrames(header!, new ArrayBuffer(7))).toThrow();
  });

  it("decodes the signed square root per frame, with land as null", () => {
    expect(frameValueAt(frames, 0, 280, 0)).toBe(0);
    expect(frameValueAt(frames, 1, 280, 0)).toBe(4);
    expect(frameValueAt(frames, 1, 280, -1)).toBeCloseTo(-4 * (64 / 127) ** 2);
    expect(frameValueAt(frames, 1, 281, 0)).toBeNull();
  });

  it("paints crests red and troughs blue, and leaves calm sea and land clear", () => {
    const pixels = paintFrame(frames, 1, mercatorRows(frames.header), new Uint8ClampedArray(16));
    expect(pixel(pixels, 0)).toEqual([...SURFACE_RAMP.stops[5], 230]);
    expect(pixel(pixels, 2)[2]).toBeGreaterThan(pixel(pixels, 2)[0]);
    expect([1, 3].map((i) => pixel(pixels, i)[3])).toEqual([0, 0]);
  });

  it("colours a late frame of small waves against its own top", () => {
    const late = parseFrames(header!, new Int8Array([10, -128, -10, 0, 127, -128, -64, 0]).buffer);
    expect(frameTop(late, 0)).toBe(10);
    expect(topMetres(late.header, 10)).toBeCloseTo(4 * (10 / 127) ** 2);
    const pixels = paintFrame(late, 0, mercatorRows(late.header), new Uint8ClampedArray(16));
    expect(pixel(pixels, 0)).toEqual([...SURFACE_RAMP.stops[5], 230]);
    expect(pixel(pixels, 2)).toEqual([...SURFACE_RAMP.stops[0], 230]);
  });

  it("does not stretch rounding noise to fill the scale", () => {
    const calm = parseFrames(header!, new Int8Array([1, -128, -1, 0, 127, -128, -64, 0]).buffer);
    expect(topMetres(calm.header, frameTop(calm, 0))).toBeGreaterThanOrEqual(0.01);
    const pixels = paintFrame(calm, 0, mercatorRows(calm.header), new Uint8ClampedArray(16));
    expect([0, 2].map((i) => pixel(pixels, i)[3])).toEqual([0, 0]);
    const still = parseFrames(header!, new Int8Array([0, -128, 0, 0, 0, -128, 0, 0]).buffer);
    expect(frameTop(still, 0)).toBe(frameTop(calm, 0));
  });
});

describe("paintGrid", () => {
  it("leaves land clear and saturates values above the top", () => {
    const pixels = paintGrid(grid, { ramp: HEIGHT_RAMP, top: 0.4 });
    expect(pixel(pixels, 2)).toEqual([0, 0, 0, 0]);
    expect(pixel(pixels, 8)).toEqual([...HEIGHT_RAMP.stops.at(-1)!, 210]);
    expect(pixel(pixels, 4)).toEqual([...HEIGHT_RAMP.stops.at(-1)!, 210]);
  });

  it("clears cells above the top when asked, as the arrival front does", () => {
    const pixels = paintGrid(grid, { ramp: ARRIVAL_RAMP, top: 0.4, clearAbove: true });
    expect(pixel(pixels, 4)[3]).toBe(210);
    expect(pixel(pixels, 5)[3]).toBe(0);
  });

  it("places each row where Web Mercator draws its latitude", () => {
    // One-degree rows from the equator to 60°S; each cell holds its row number.
    const height = 61;
    const tall: Grid = {
      header: {
        ...grid.header,
        ...{ west: 0, east: 1, north: 0, south: -60, width: 2, height, scale: 1 },
      },
      values: Uint16Array.from({ length: height * 2 }, (_, i) => Math.floor(i / 2)),
    };
    const rows = mercatorRows(tall.header);
    // The image's middle row lies at the Mercator midpoint of 0.5°N..60.5°S,
    // 35.4°S, not the linear midpoint at 30°S.
    expect(rows[30]).toBe(35);
    expect([rows[0], rows[height - 1]]).toEqual([0, height - 1]);
    const pixels = paintGrid(tall, { ramp: HEIGHT_RAMP, top: 60 });
    expect(pixel(pixels, 30 * 2).slice(0, 3)).toEqual(
      colorAt(HEIGHT_RAMP, Math.round((35 / 60) * 255) / 255),
    );
  });

  it("fades the weakest cells in from clear", () => {
    const pixels = paintGrid(grid, { ramp: HEIGHT_RAMP, top: 0.8, fade: [0.2, 0.7] });
    expect([0, 1, 3, 4, 7].map((i) => pixel(pixels, i)[3])).toEqual([0, 0, 42, 84, 210]);
  });
});
