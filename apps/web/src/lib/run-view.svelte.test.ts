import { flushSync } from "svelte";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { type RunSource, RunView } from "./run-view.svelte";

const HEADER = {
  west: 280,
  east: 281,
  south: -1,
  north: 0,
  width: 2,
  height: 2,
  scale: 0.01,
  nodata: 65535,
  unit: "m",
};

const COMPUTING: RunSource = {
  id: "abc",
  status: "running",
  jobs: [],
  calculation: null,
  travelTimes: null,
  details: null,
  error: null,
  outputs: [],
  documents: {},
  outputsExpiredAt: null,
};

const FORECAST: RunSource = {
  ...COMPUTING,
  status: "completed",
  outputs: ["max_height_grid", "arrival_time_grid"],
  documents: {
    max_height_grid_header: HEADER,
    arrival_time_grid_header: { ...HEADER, scale: 1, unit: "s" },
  },
};

const TRAVEL_TIMES = { arrival_times: {}, distances: {} };

const fetch = vi.fn<(url: string) => Promise<Response>>();
const cleanups: (() => void)[] = [];

/** A view over a run the test changes, inside an effect root as a page would hold it. */
function mount(initial: RunSource) {
  let source = $state.raw(initial);
  const finished = vi.fn<() => void>();
  let view!: RunView;
  cleanups.push(
    $effect.root(() => {
      view = new RunView(() => source, finished);
    }),
  );
  flushSync();
  return {
    view,
    finished,
    set: (next: RunSource) => {
      source = next;
      flushSync();
    },
  };
}

const gridBytes = () => new Response(new Uint16Array([1, 2, 3, 4]).buffer);

beforeEach(() => {
  vi.useFakeTimers();
  vi.stubGlobal("fetch", fetch);
});

afterEach(() => {
  for (const cleanup of cleanups.splice(0)) cleanup();
  vi.unstubAllGlobals();
  vi.useRealTimers();
  fetch.mockReset();
});

describe("RunView", () => {
  it("follows a run until it finishes and keeps what a later frame leaves out", async () => {
    const frames = [
      { status: "running", travel_times: TRAVEL_TIMES },
      { status: "completed", outputs: ["mareogram"] },
    ];
    fetch.mockImplementation(() => Promise.resolve(Response.json(frames.shift())));
    const { view, finished } = mount(COMPUTING);

    await vi.runAllTimersAsync();

    expect(fetch.mock.calls.map(([url]) => url)).toEqual([
      "/simulations/abc/status",
      "/simulations/abc/status",
    ]);
    expect(view.completed).toBe(true);
    expect(view.live.outputs).toEqual(["mareogram"]);
    expect(view.live.travelTimes).toMatchObject(TRAVEL_TIMES);
    expect(finished).toHaveBeenCalledOnce();
  });

  it("says the stream is lost, and forgets it when the page loads the run again", async () => {
    fetch.mockRejectedValue(new TypeError("network"));
    const { view, set } = mount(COMPUTING);

    await vi.runAllTimersAsync();
    expect(view.lostStream).toBe(true);

    set({ ...COMPUTING, status: "failed", error: "boom" });
    expect([view.lostStream, view.reconnecting, view.finished]).toEqual([false, false, true]);
    expect(view.live.error).toBe("boom");
  });

  it("loads the grids of a finished forecast, once for the same outputs", async () => {
    fetch.mockImplementation(() => Promise.resolve(gridBytes()));
    const { view } = mount(FORECAST);
    expect(view.hasGrids).toBe(true);
    expect(view.extent).not.toBeNull();

    await vi.runAllTimersAsync();
    flushSync();

    expect(fetch.mock.calls.map(([url]) => url)).toEqual([
      "/simulations/abc/outputs/max_height_grid",
      "/simulations/abc/outputs/arrival_time_grid",
    ]);
    expect(view.error).toBeNull();
  });

  it("reports grids that do not load", async () => {
    fetch.mockImplementation(() => Promise.resolve(new Response(null, { status: 500 })));
    const { view } = mount(FORECAST);
    await vi.runAllTimersAsync();
    expect(view.gridError).toBe("max_height_grid answered 500");
    expect(view.error).toBe(view.gridError);
  });

  it("asks for no grids once the files were deleted", () => {
    const { view } = mount({ ...FORECAST, outputsExpiredAt: new Date("2026-12-01") });
    expect(view.hasGrids).toBe(false);
    expect(fetch).not.toHaveBeenCalled();
  });

  it("reports records it cannot read and still shows the run", () => {
    const { view } = mount({
      ...COMPUTING,
      status: "completed",
      documents: { station_records: { time: "?" } },
    });
    expect(view.records).toBeNull();
    expect(view.error).toBeTruthy();
    expect(view.completed).toBe(true);
  });
});
