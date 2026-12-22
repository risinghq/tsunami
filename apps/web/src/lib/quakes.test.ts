import { describe, expect, it } from "vitest";

import { colorAt } from "./forecast-grid";
import {
  formatAcceleration,
  formatDepth,
  formatIntensity,
  formatPeruClock,
  groupByDay,
  INTENSITY_RAMP,
  INTENSITY_TOP,
  layersOf,
  loadQuakeLayer,
  parseQuakeStations,
  QUAKE_LAYERS,
  quakeFile,
  quakePage,
  regimeLabel,
} from "./quakes";

function station(name: string, distance: number, extra: Record<string, unknown> = {}) {
  return {
    type: "Feature",
    geometry: { type: "Point", coordinates: [-77, -12] },
    properties: {
      station: name,
      observed: 0.5,
      predicted: 0.4,
      residual: 0.22,
      distance,
      ...extra,
    },
  };
}

describe("layersOf", () => {
  it("offers only layers whose grid and stations were written", () => {
    const files = [
      "mmi.json",
      "mmi.u16",
      "pga.json",
      "pga.u16",
      "pga.geojson",
      "psa1.json",
      "psa1.u16",
    ];

    expect(layersOf(files).map((layer) => layer.grid)).toEqual(["mmi", "pga"]);
  });

  it("offers nothing for a map that failed", () => {
    expect(layersOf([])).toEqual([]);
  });
});

describe("quakeFile", () => {
  it("names a file by the quantity it holds", () => {
    const label = (name: string) => quakeFile(name).label;
    const { label: intensity } = QUAKE_LAYERS[0];

    expect(label("mmi.u16")).toBe(`Grilla: ${intensity}`);
    expect(label("mmi-sigma.json")).toBe(`Cabecera de la grilla: ${intensity}, incertidumbre`);
    // The period carries a dot of its own.
    expect(label("psa0.3.geojson")).toMatch(/^Estaciones: .*0[.,]3/u);
  });

  it("keeps the name of a file it does not know", () => {
    expect(quakeFile("notes.txt").label).toBe("notes.txt");
  });
});

describe("parseQuakeStations", () => {
  it("reads stations nearest first with their position", () => {
    const stations = parseQuakeStations({
      type: "FeatureCollection",
      features: [station("FAR", 90_000), station("NEAR", 20_000, { intensity: 5.4 })],
    });

    expect(stations.map((s) => s.station)).toEqual(["NEAR", "FAR"]);
    expect(stations[0]).toMatchObject({ lon: -77, lat: -12, intensity: 5.4 });
    expect(stations[1].intensity).toBeUndefined();
  });

  it("rejects a file without the model's values", () => {
    const broken = {
      type: "FeatureCollection",
      features: [{ geometry: { coordinates: [0, 0] }, properties: {} }],
    };

    expect(() => parseQuakeStations(broken)).toThrow("incomplete");
  });
});

describe("loadQuakeLayer", () => {
  it("reads only the grid's bytes, with the header and stations from the page", async () => {
    const header = {
      west: 280,
      east: 281,
      south: -1,
      north: 0,
      width: 2,
      height: 2,
      scale: 0.01,
      nodata: 65535,
      unit: "MMI",
      order: "rows from north to south",
    };
    const documents = {
      "mmi.json": header,
      "pga.geojson": { type: "FeatureCollection", features: [station("A", 1)] },
    };
    const asked: string[] = [];
    const fetch = ((url: string) => {
      asked.push(url);
      return Promise.resolve(
        url === "/q/mmi.u16"
          ? new Response(new Uint16Array([100, 200, 300, 400]).buffer)
          : new Response(null, { status: 404 }),
      );
    }) as typeof globalThis.fetch;

    const layer = await loadQuakeLayer(fetch, "/q", QUAKE_LAYERS[0], documents);

    expect(asked).toEqual(["/q/mmi.u16"]);
    expect(layer.grid.header.unit).toBe("MMI");
    expect(layer.stations.map((s) => s.station)).toEqual(["A"]);
  });

  it("names the file that failed", async () => {
    const fetch = (() =>
      Promise.resolve(new Response(null, { status: 404 }))) as unknown as typeof globalThis.fetch;

    await expect(loadQuakeLayer(fetch, "/q", QUAKE_LAYERS[1], {})).rejects.toThrow(
      "pga.u16 answered 404",
    );
  });
});

describe("intensity", () => {
  it("rounds to a Roman degree within I to X", () => {
    expect(formatIntensity(5.4)).toBe("V");
    expect(formatIntensity(5.5)).toBe("VI");
    expect(formatIntensity(0.3)).toBe("I");
    expect(formatIntensity(11)).toBe("X");
  });

  it("gives each degree its own ramp stop", () => {
    expect(colorAt(INTENSITY_RAMP, 6 / INTENSITY_TOP)).toEqual([255, 255, 0]);
    expect(colorAt(INTENSITY_RAMP, 10 / INTENSITY_TOP)).toEqual([200, 0, 0]);
  });
});

describe("formatting", () => {
  it("shows acceleration in cm/s² to three figures", () => {
    expect(formatAcceleration(0.123456)).toBe("12.3 cm/s²");
    expect(formatAcceleration(2.5)).toBe("250 cm/s²");
  });

  it("shows depth in kilometres", () => {
    expect(formatDepth(33_400)).toBe("33 km");
  });

  it("names the tectonic regime in Spanish", () => {
    expect(regimeLabel("interface")).toBe("Interplaca");
    expect(regimeLabel(null)).toBeNull();
  });
});

describe("the quake list", () => {
  it("groups by the Peru calendar day, where UTC has already turned", () => {
    const days = groupByDay([
      { origin: "2026-12-09T03:00:00Z" },
      { origin: "2026-12-08T15:00:00Z" },
      { origin: "2026-12-08T04:59:00Z" },
    ]);
    expect(days.map((d) => [d.day, d.quakes.length])).toEqual([
      ["2026-12-08", 2],
      ["2026-12-07", 1],
    ]);
    expect(days[0].label).toBe("Martes, 8 de diciembre de 2026");
    expect(formatPeruClock(new Date("2026-12-09T03:00:00Z"))).toBe("22:00");
  });

  const hundredTwenty = Array.from({ length: 120 }, (_, i) => i);

  it.each([
    ["no page", null, 1, 50],
    ["the last page", "3", 3, 20],
  ])("serves %s", (_, requested, page, count) => {
    const result = quakePage(hundredTwenty, requested);
    expect(result).toMatchObject({ page, pages: 3 });
    expect(result?.quakes).toHaveLength(count);
  });

  it.each([
    ["past the end", "4"],
    ["zero", "0"],
    ["text", "dos"],
    ["a fraction", "1.5"],
  ])("refuses %s", (_, requested) => {
    expect(quakePage(hundredTwenty, requested)).toBeNull();
  });

  it("serves one empty page for an empty list", () => {
    expect(quakePage([], null)).toEqual({ quakes: [], page: 1, pages: 1 });
  });
});
