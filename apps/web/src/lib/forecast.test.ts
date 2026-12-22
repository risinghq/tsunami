import { describe, expect, it, vi } from "vitest";

import { documentsFor } from "#lib/server/preview/canned.js";

import {
  floodExtent,
  type ForecastDocuments,
  isForecast,
  loadGrids,
  readDocuments,
  readFlood,
  readRecords,
} from "./forecast";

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

const STATIONS = {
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
};

const TIDES = {
  origin: "2026-10-09T09:30:00Z",
  stations: [
    {
      name: "Callao",
      gauge: "call",
      mhw: 0.4,
      series: [0.05, 0.15],
      levels: {
        predicted: { arrival: 0.1, highest: 0.35 },
        mhw: { arrival: 0.4, highest: 0.65 },
      },
    },
  ],
};

const DOCUMENTS: ForecastDocuments = {
  max_height_grid_header: { ...HEADER, unit: "m" },
  arrival_time_grid_header: { ...HEADER, scale: 1, unit: "s" },
  station_records: STATIONS,
  tides: TIDES,
};

// `flooding.json` as the engine writes it.
const FLOOD = {
  coast: "callao",
  terrain: "deltadtm",
  datum: "mhw",
  sea_level: 0.2655,
  seconds: 10800,
  area: 1.4,
  deepest: 5.2,
  deepest_at: [-77.15, -12.05],
  reach: 0.6,
  reach_at: [-77.14, -12.04],
};

const FLOODED: ForecastDocuments = {
  ...DOCUMENTS,
  flood_grid_header: { ...HEADER, unit: "m" },
  flood_summary: FLOOD,
};

const GRIDS: Record<string, () => Response> = {
  flood_grid: () => new Response(new Uint16Array([520, 65535, 65535, 65535]).buffer),
  max_height_grid: () => new Response(new Uint16Array([10, 20, 30, 65535]).buffer),
  arrival_time_grid: () => new Response(new Uint16Array([60, 120, 180, 65535]).buffer),
};

function fakeFetch(missing?: string) {
  return vi.fn((url: string) => {
    const name = url.split("/").at(-1)!;
    return Promise.resolve(
      name === missing ? new Response("gone", { status: 404 }) : GRIDS[name](),
    );
  });
}

describe("loadGrids", () => {
  it("fetches only the two grids and reads them with the job row's headers", async () => {
    const fetch = fakeFetch();
    const grids = await loadGrids(fetch as never, "/simulations/s/outputs", DOCUMENTS);

    expect(fetch.mock.calls.map(([url]) => url).sort()).toEqual([
      "/simulations/s/outputs/arrival_time_grid",
      "/simulations/s/outputs/max_height_grid",
    ]);
    expect([...grids.height.values]).toEqual([10, 20, 30, 65535]);
    expect(grids.arrival.header.unit).toBe("s");
    expect(grids.flood).toBeNull();
  });

  it("fetches the flood's grid for a run that flooded a coast", async () => {
    const grids = await loadGrids(fakeFetch() as never, "/o", FLOODED);
    expect([...grids.flood!.values]).toEqual([520, 65535, 65535, 65535]);
  });

  it("names the output that failed", async () => {
    await expect(
      loadGrids(fakeFetch("arrival_time_grid") as never, "/o", DOCUMENTS),
    ).rejects.toThrow(/arrival_time_grid answered 404/u);
  });
});

describe("readRecords", () => {
  it("reads the station records and the tides from the job row", () => {
    const records = readRecords(DOCUMENTS);

    expect(records.stations.stations[0].name).toBe("Callao");
    expect(records.tides?.stations[0].levels.predicted.arrival).toBe(0.1);
  });

  it("has no tides for a job that predates them", () => {
    const { tides: _, ...older } = DOCUMENTS;
    expect(readRecords(older).tides).toBeNull();
  });

  it("fails when the job row has no station records", () => {
    expect(() => readRecords({})).toThrow(/station_records is missing/u);
  });
});

describe("readFlood", () => {
  it("reads the flood and frames its coast", () => {
    const flood = readFlood(FLOODED);
    expect(flood).toMatchObject({ coast: "callao", area: 1.4, reach: 0.6 });
    expect(floodExtent(FLOODED, flood)).toHaveLength(4);
  });

  it("reads a flood that predates the sea level as one at mean sea level", () => {
    const { datum: _, sea_level: __, ...older } = FLOOD;
    const flood = readFlood({ ...FLOODED, flood_summary: older });
    expect(flood).toMatchObject({ datum: "msl", sea_level: 0 });
  });

  it("has nothing to frame when the sea stayed out", () => {
    const dry = { ...FLOOD, area: 0, deepest: 0, reach: 0, deepest_at: null, reach_at: null };
    const flood = readFlood({ ...FLOODED, flood_summary: dry });
    expect(flood?.area).toBe(0);
    expect(floodExtent(FLOODED, flood)).toBeNull();
  });

  it.each([
    ["msl", 0],
    ["mhw", 0.27],
  ] as const)("reads the preview's flood at %s", (datum, level) => {
    const flooded = documentsFor("forecast", {
      Mw: 8.9,
      h: 20,
      lat0: -12.3,
      lon0: -77.9,
      origin: "2026-10-09T23:30:00Z",
      flood: { coast: "callao", terrain: "deltadtm", datum },
    });
    const flood = readFlood(flooded);
    expect(flood).toMatchObject({ coast: "callao", datum, sea_level: level });
    expect(floodExtent(flooded, flood)).toHaveLength(4);
  });

  it("has no flood for a run without a coast", () => {
    expect(readFlood(DOCUMENTS)).toBeNull();
  });
});

describe("readDocuments", () => {
  it("reads both the records and the flood", () => {
    expect(readDocuments(FLOODED)).toMatchObject({
      records: { stations: { stations: [{ name: "Callao" }] } },
      flood: { coast: "callao" },
      error: null,
    });
  });

  it("has neither for a run without station records", () => {
    expect(readDocuments({})).toEqual({ records: null, flood: null, error: null });
  });

  it("says why they cannot be read", () => {
    const { records, error } = readDocuments({ ...DOCUMENTS, station_records: "broken" });
    expect(records).toBeNull();
    expect(error).not.toBeNull();
  });
});

describe("isForecast", () => {
  it("knows a forecast job by its height grid", () => {
    expect(isForecast(["max_height_grid", "station_records"])).toBe(true);
    expect(isForecast(["max_height_map"])).toBe(false);
  });
});
