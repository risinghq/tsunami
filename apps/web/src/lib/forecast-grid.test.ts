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

  it("runs past 180 for a grid across the antimeridian", () => {
    const [[west], [east]] = gridCorners({ ...grid.header, west: 179, east: 181 });
    expect([west, east]).toEqual([178.5, 181.5]);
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

describe("paintGrid", () => {
  const pixel = (pixels: Uint8ClampedArray, i: number) => [...pixels.slice(i * 4, i * 4 + 4)];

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
