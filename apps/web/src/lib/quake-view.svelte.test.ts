import { flushSync } from "svelte";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { parseGrid } from "./forecast-grid";
import { QuakeView, type QuakeSource } from "./quake-view.svelte";
import { QUAKE_LAYERS, type QuakeStation } from "./quakes";

const [INTENSITY, PGA] = QUAKE_LAYERS;

// Two columns at 280 and 281 E, two rows at 0 and 1 S: a weak west column and a strong east one.
const grid = (scale: number, unit: string, weak: number, strong: number) =>
  parseGrid(
    { west: 280, east: 281, south: -1, north: 0, width: 2, height: 2, nodata: 65535, scale, unit },
    new Uint16Array([weak, strong, weak, strong]).buffer,
  );

// MMI 1.0 and 6.2; PGA 0.01 and 0.5 m/s².
const MMI = grid(0.1, "MMI", 10, 62);
const ACCELERATION = grid(0.001, "m/s²", 10, 500);

const STATION: QuakeStation = {
  station: "NNA",
  lon: -76.84,
  lat: -11.99,
  observed: 0.4,
  predicted: 0.3,
  residual: 0.29,
  distance: 80_000,
};

const WEST = { lon: -80, lat: 0 };
const EAST = { lon: -79, lat: 0 };

/** A view over a source the test changes, inside an effect root as a component would hold it. */
function mount(initial: QuakeSource) {
  let source = $state.raw(initial);
  let view!: QuakeView;
  const cleanup = $effect.root(() => {
    view = new QuakeView(() => source);
  });
  flushSync();
  return {
    view,
    cleanup,
    set: (next: QuakeSource) => {
      source = next;
    },
  };
}

/** The alpha of each cell in the painted image, west to east along the top row. */
const alphas = (view: QuakeView) => {
  const data = view.image!.image.data;
  return [data[3], data[7]];
};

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
});

describe("QuakeView", () => {
  it("shows the stations before the grid arrives, and paints nothing until it does", () => {
    const { view, cleanup } = mount({ layer: INTENSITY, data: null, stations: [STATION] });
    view.pointer = WEST;
    expect(view.loaded).toBe(false);
    expect(view.image).toBeNull();
    expect(view.readout).toBeNull();
    expect(view.points).toEqual([{ lat: -11.99, lon: -76.84 }]);
    cleanup();
  });

  it("paints intensity on the fixed scale, fades weak shaking out and reads the degree", () => {
    const { view, cleanup } = mount({
      layer: INTENSITY,
      data: { grid: MMI, stations: [STATION] },
      stations: [STATION],
    });
    expect(view.top).toBe(10);
    expect(view.image?.image).toMatchObject({ width: 2, height: 2 });
    expect(view.image?.corners).toHaveLength(4);
    expect(alphas(view)).toEqual([0, 230]);

    view.pointer = EAST;
    expect(view.readout).toBe("VI (6.2)");
    view.pointer = { lon: -70, lat: 0 };
    expect(view.readout).toBe("Sin dato");
    cleanup();
  });

  it("scales acceleration to the event's own peak and reads it in cm/s²", () => {
    const { view, cleanup, set } = mount({ layer: INTENSITY, data: null, stations: [] });
    set({ layer: PGA, data: { grid: ACCELERATION, stations: [] }, stations: [] });
    flushSync();
    expect(view.intensity).toBe(false);
    expect(view.top).toBeCloseTo(0.5);
    expect(alphas(view)).toEqual([0, 230]);

    view.pointer = EAST;
    expect(view.readout).toBe("50 cm/s²");
    cleanup();
  });
});
