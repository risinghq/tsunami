import { describe, expect, it, vi } from "vitest";

import { isForecast, loadForecast } from "./forecast";

const HEADER = {
  west: 280,
  east: 281,
  south: -1,
  north: 0,
  width: 2,
  height: 2,
  scale: 0.01,
  nodata: 65535,
  order: "rows from north to south",
};

const FILES: Record<string, () => Response> = {
  max_height_grid_header: () => Response.json({ ...HEADER, unit: "m" }),
  max_height_grid: () => new Response(new Uint16Array([10, 20, 30, 65535]).buffer),
  arrival_time_grid_header: () => Response.json({ ...HEADER, scale: 1, unit: "s" }),
  arrival_time_grid: () => new Response(new Uint16Array([60, 120, 180, 65535]).buffer),
  station_records: () =>
    Response.json({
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
      ],
      skipped: [],
    }),
};

function fakeFetch(missing?: string) {
  return vi.fn((url: string) => {
    const name = url.split("/").at(-1)!;
    return Promise.resolve(
      name === missing ? new Response("gone", { status: 404 }) : FILES[name](),
    );
  });
}

describe("loadForecast", () => {
  it("reads both grids and the station records from the outputs route", async () => {
    const fetch = fakeFetch();
    const forecast = await loadForecast(fetch as never, "/simulations/s/outputs");

    expect(fetch).toHaveBeenCalledWith("/simulations/s/outputs/max_height_grid");
    expect([...forecast.height.values]).toEqual([10, 20, 30, 65535]);
    expect(forecast.arrival.header.unit).toBe("s");
    expect(forecast.stations.stations[0].name).toBe("Callao");
  });

  it("names the output that failed", async () => {
    await expect(loadForecast(fakeFetch("arrival_time_grid") as never, "/o")).rejects.toThrow(
      /arrival_time_grid answered 404/u,
    );
  });
});

describe("isForecast", () => {
  it("knows a forecast job by its height grid", () => {
    expect(isForecast(["max_height_grid", "station_records"])).toBe(true);
    expect(isForecast(["max_height_map"])).toBe(false);
  });
});
