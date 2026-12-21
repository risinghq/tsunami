import { flushSync } from "svelte";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { calculationFor } from "#lib/server/preview/canned.js";

import { EstimateView } from "./estimate-view.svelte";
import type { EarthquakeForm } from "./schema/earthquake";

const QUAKE: EarthquakeForm = {
  magnitude: 8,
  depth: 10,
  latitude: -20.5,
  longitude: -70.5,
  datetime: "2026-10-09T23:30",
  points: [],
};

const calculation = calculationFor({
  Mw: 8,
  h: 10,
  lat0: -20.5,
  lon0: -70.5,
  origin: "2026-10-09T23:30:00Z",
});

const send = vi.fn<typeof fetch>();
let stop: () => void;

function open(initial: EarthquakeForm | null) {
  let quake = $state.raw(initial);
  let view!: EstimateView;
  stop = $effect.root(() => {
    view = new EstimateView(() => quake);
  });
  return {
    view,
    edit: async (next: EarthquakeForm | null) => {
      quake = next;
      await settle();
    },
  };
}

async function settle() {
  flushSync();
  await vi.runAllTimersAsync();
  flushSync();
}

beforeEach(() => {
  vi.useFakeTimers();
  vi.stubGlobal("fetch", send);
  send.mockReset().mockImplementation(() =>
    Promise.resolve(
      Response.json({
        calculation,
        travel_times: { arrival_times: { Ilo: "2026-10-10T00:28:00Z" }, distances: {} },
      }),
    ),
  );
});

afterEach(() => {
  stop();
  vi.useRealTimers();
  vi.unstubAllGlobals();
});

describe("estimate view", () => {
  it("opens loading for a complete quake and then shows its first arrival and fault", async () => {
    const { view } = open(QUAKE);
    expect(view.state).toBe("loading");
    await settle();
    expect(view.state).toBe("ready");
    expect(view.firstArrival).toMatchObject({ port: "Ilo", minutes: 58 });
    expect(view.faultCorners).toHaveLength(calculation.rectangle_corners.length);
  });

  it("asks again only when the values change", async () => {
    const { edit } = open(QUAKE);
    await settle();
    await edit({ ...QUAKE });
    expect(send).toHaveBeenCalledTimes(1);
    await edit({ ...QUAKE, magnitude: 8.5 });
    expect(send).toHaveBeenCalledTimes(2);
  });

  it("keeps the old result while a new one fails, without its fault, and retries", async () => {
    const { view, edit } = open(QUAKE);
    await settle();
    send.mockImplementation(() => Promise.resolve(new Response(null, { status: 500 })));
    await edit({ ...QUAKE, magnitude: 8.5 });
    expect(view.state).toBe("error");
    expect(view.faultCorners).toBeNull();

    const asked = send.mock.calls.length;
    view.retry();
    await settle();
    expect(send.mock.calls.length).toBeGreaterThan(asked);
  });

  it("shows nothing for an incomplete quake", async () => {
    const { view, edit } = open(null);
    expect(view.state).toBe("incomplete");
    await edit(QUAKE);
    await edit(null);
    expect([view.state, view.shown, view.firstArrival]).toEqual(["incomplete", null, undefined]);
  });
});
