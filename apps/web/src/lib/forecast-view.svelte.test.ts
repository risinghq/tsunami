import { flushSync } from "svelte";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { type ForecastGrids, readRecords } from "./forecast";
import { parseGrid } from "./forecast-grid";
import { ForecastView, type ForecastSource } from "./forecast-view.svelte";
import { type Frames, parseFrames, parseFramesHeader } from "./surface-frames";

const NODATA = 65535;

// Three columns at 280, 281 and 282 E, three rows at 0, 1 and 2 S. The north-east cell is land.
const HEADER = {
  west: 280,
  east: 282,
  south: -2,
  north: 0,
  width: 3,
  height: 3,
  nodata: NODATA,
  order: "rows from north to south",
};

const grid = (scale: number, unit: string, values: number[]) =>
  parseGrid({ ...HEADER, scale, unit }, new Uint16Array(values).buffer);

// Heights 0.1 to 0.8 m; arrivals 10 to 80 minutes.
const GRIDS: ForecastGrids = {
  height: grid(0.01, "m", [10, 20, NODATA, 30, 40, 50, 60, 70, 80]),
  arrival: grid(60, "s", [10, 20, NODATA, 30, 40, 50, 60, 70, 80]),
};

const RECORDS = readRecords({
  station_records: {
    time: [0, 60],
    stations: [
      {
        name: "Callao",
        lon: -77.2,
        lat: -12.1,
        cell: { lon: -77.25, lat: -12.1, depth: 12, distance: 4.1 },
        arrival: 60,
        peak: 0.2,
        series: [0, 0.2],
      },
      {
        name: "Playa",
        lon: -77.5,
        lat: -12.5,
        cell: { lon: -77.5, lat: -12.5, depth: 30, distance: 0.5 },
        arrival: 120,
        peak: 0.1,
        series: [0, 0.1],
      },
    ],
    skipped: [],
  },
});

// Two frames of the 2×2 grid at 280..281 E, 0..1 S: calm, then a 4 m crest at the north-west
// cell and a trough at the south-west one. The north-east cell is land.
const FRAMES_HEADER = parseFramesHeader({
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
})!;
const FRAMES = parseFrames(FRAMES_HEADER, new Int8Array([0, -128, 0, 0, 127, -128, -64, 0]).buffer);

const CALLAO_WEST = { lon: -80, lat: 0 };
const LAND = { lon: -78, lat: 0 };

/** A view over a source the test changes, inside an effect root as a component would hold it. */
function mount(initial: ForecastSource) {
  const source = $state.raw(initial);
  let view!: ForecastView;
  const cleanup = $effect.root(() => {
    view = new ForecastView(() => source);
  });
  flushSync();
  return { view, cleanup };
}

beforeEach(() => {
  // ImageData is a DOM class; the map only reads its pixels and size.
  vi.stubGlobal(
    "ImageData",
    class {
      constructor(
        readonly data: Uint8ClampedArray,
        readonly width: number,
        readonly height: number,
      ) {}
    },
  );
});

afterEach(() => {
  vi.unstubAllGlobals();
  vi.useRealTimers();
});

describe("ForecastView", () => {
  it("draws nothing and reads nothing while the grids download", () => {
    const { view, cleanup } = mount({ records: null, grids: null, frames: null });
    view.pointer = CALLAO_WEST;
    expect(view.image).toBeNull();
    expect(view.readout).toBeNull();
    expect(view.points).toEqual([]);
    cleanup();
  });

  it("paints the chosen grid and reads the value under the pointer", () => {
    const { view, cleanup } = mount({ records: RECORDS, grids: GRIDS, frames: null });
    // A record that is no station is a point the user added, drawn apart.
    expect(view.points).toEqual([
      { name: "Callao", lat: -12.1, lon: -77.2, own: false },
      { name: "Playa", lat: -12.5, lon: -77.5, own: true },
    ]);
    expect(view.heightMax).toBeCloseTo(0.8);
    expect(view.arrivalTop).toBe(4800);

    expect(view.image?.image).toMatchObject({ width: 3, height: 3 });
    expect(view.image?.corners).toHaveLength(4);
    view.pointer = CALLAO_WEST;
    expect(view.readout).toBe("10 cm");
    view.pointer = LAND;
    expect(view.readout).toBe("Sin dato");

    view.layer = "arrival";
    view.pointer = CALLAO_WEST;
    expect(view.grid).toBe(GRIDS.arrival);
    expect(view.readout).toBe("10 min");
    cleanup();
  });

  it("keeps the height scale open on a sea the wave leaves calm", () => {
    const calm = { ...GRIDS, height: grid(0.01, "m", [0, 0, NODATA, 0, 0, 0, 0, 0, 0]) };
    const { view, cleanup } = mount({ records: null, grids: calm, frames: null });
    expect(view.heightTop).toBe(0.01);
    cleanup();
  });

  it("loads the frames once, when the reader opens them, and plays them in a loop", async () => {
    // The player's clock is fake; the promise that delivers the frames is real.
    vi.useFakeTimers({ toFake: ["setInterval", "clearInterval"] });
    const surface = Promise.resolve(FRAMES);
    const load = vi.fn(() => surface);
    const { view, cleanup } = mount({
      records: null,
      grids: GRIDS,
      frames: { header: FRAMES_HEADER, load },
    });
    expect(load).not.toHaveBeenCalled();

    view.layer = "surface";
    flushSync();
    await vi.waitFor(() => {
      expect(view.surface).toEqual(FRAMES);
    });
    flushSync();
    expect(view.playing).toBe(true);
    expect(view.frame).toBe(0);

    view.pointer = CALLAO_WEST;
    expect(view.readout).toBe("+0 mm");
    vi.advanceTimersByTime(125);
    expect(view.frame).toBe(1);
    expect(view.surfaceTime).toBe(300);
    expect(view.readout).toBe("+4.00 m");
    view.pointer = { lon: -80, lat: -1 };
    expect(view.readout).toMatch(/^−/u);

    // The last frame holds before the loop starts again.
    vi.advanceTimersByTime(6 * 125);
    expect(view.frame).toBe(1);
    vi.advanceTimersByTime(125);
    expect(view.frame).toBe(0);

    view.layer = "height";
    flushSync();
    view.layer = "surface";
    flushSync();
    expect(load).toHaveBeenCalledTimes(1);
    cleanup();
  });

  it("reports frames that fail to load", async () => {
    const failure = Promise.reject(new Error("surface_frames: 404"));
    const { view, cleanup } = mount({
      records: null,
      grids: GRIDS,
      frames: { header: FRAMES_HEADER, load: (): Promise<Frames> => failure },
    });
    view.layer = "surface";
    flushSync();
    await vi.waitFor(() => {
      expect(view.surfaceError).not.toBeNull();
    });
    expect(view.surfaceError).toBe("surface_frames: 404");
    expect(view.playing).toBe(false);
    cleanup();
  });
});
