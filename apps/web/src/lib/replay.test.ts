import { describe, expect, it } from "vitest";

import { highest, paintSea, readFrames, shareOf } from "./replay.js";
import type { FramesHeader } from "./surface-frames.js";

const header: FramesHeader = {
  west: -80,
  east: -78,
  north: 0,
  south: -1,
  width: 3,
  height: 2,
  count: 2,
  time: [0, 300],
  scale: 1.2,
  nodata: -128,
};
const CALM = [0, 0, 0, 0, 0, -128];

async function gzipped(values: number[]): Promise<Blob> {
  const packed = new Blob([Int8Array.from(values)])
    .stream()
    .pipeThrough(new CompressionStream("gzip"));
  return new Response(packed).blob();
}

describe("a replay", () => {
  it("unpacks its snapshots and paints crests, troughs, calm sea and land apart", async () => {
    // 0.3 m is a quarter of the scale, so half of 127 already takes the full colour.
    const frames = await readFrames(header, await gzipped([...CALM, 64, 32, -64, 0, 127, -128]));
    const pixels = paintSea(frames, 1);
    const alphas = Array.from({ length: 6 }, (_, cell) => pixels[cell * 4 + 3]);

    expect(alphas).toEqual([255, 129, 255, 0, 255, 0]);
    expect(pixels[0]).toBeGreaterThan(pixels[2]);
    expect(pixels[8]).toBeLessThan(pixels[10]);
    expect(paintSea(frames, 0).every((value) => value === 0)).toBe(true);
  });

  it("places a port by the cell's edges, not its centre", () => {
    expect(shareOf(header, { lat: 0, lon: -80 })).toEqual({ x: 1 / 6, y: 1 / 4 });
    expect(shareOf(header, { lat: -0.5, lon: -79 })).toEqual({ x: 0.5, y: 0.5 });
  });

  it("finds the highest sea, not the deepest trough", () => {
    expect(highest([0, 60, 120, 180], [0, -2, 1, 0.5])).toEqual({ metres: 1, second: 120 });
  });
});
