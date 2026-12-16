import type { Map as MapLibre } from "maplibre-gl";
import { describe, expect, it } from "vitest";

import { addDataLayers, faultData, pointData } from "./map-layers";
import { STATIONS } from "./stations";

interface Layer {
  id: string;
  type: string;
  layout?: Record<string, unknown>;
}

/** A loaded basemap style: a fill, then two label layers. MapLibre itself needs WebGL. */
function basemap() {
  const layers: Layer[] = [
    { id: "water", type: "fill" },
    { id: "place", type: "symbol", layout: { "text-field": ["get", "name"] } },
    { id: "shield", type: "symbol" },
  ];
  const sources = new Map<string, unknown>();
  const map = {
    getStyle: () => ({ layers }),
    getLayoutProperty: (id: string, key: string) => layers.find((l) => l.id === id)?.layout?.[key],
    setLayoutProperty: (id: string, key: string, value: unknown) => {
      const layer = layers.find((l) => l.id === id);
      if (layer) layer.layout = { ...layer.layout, [key]: value };
    },
    addSource: (id: string, spec: { data: unknown }) => sources.set(id, spec.data),
    addLayer: (layer: Layer, before?: string) => {
      const at = before === undefined ? layers.length : layers.findIndex((l) => l.id === before);
      layers.splice(at, 0, layer);
    },
  };
  return { map: map as unknown as MapLibre, layers, sources };
}

const corners = [
  { lat: -11, lon: -79 },
  { lat: -11, lon: -77 },
  { lat: -13, lon: -77 },
  { lat: -13, lon: -79 },
];

describe("addDataLayers", () => {
  it("draws the fault under the place names and the ports, named, above them", () => {
    const { map, layers, sources } = basemap();
    addDataLayers(map, { accent: "#06c", dark: false, faultCorners: corners, points: STATIONS });

    expect(layers.map((l) => l.id)).toEqual([
      "water",
      "fault-fill",
      "fault-line",
      "place",
      "shield",
      "points",
      "point-names",
    ]);
    expect(sources.get("fault")).toEqual(faultData(corners));
    expect(sources.get("points")).toEqual(pointData(STATIONS));
  });

  it("labels places in Spanish where OpenStreetMap has a Spanish name, and leaves unlabelled layers alone", () => {
    const { map, layers } = basemap();
    addDataLayers(map, { accent: "#06c", dark: true, faultCorners: null, points: [] });

    const field = (id: string) => layers.find((l) => l.id === id)?.layout?.["text-field"];
    expect(field("place")).toEqual(["coalesce", ["get", "name:es"], ["get", "name"]]);
    expect(field("shield")).toBeUndefined();
  });
});

describe("faultData", () => {
  it("draws a fault only once it has a closed area", () => {
    expect(faultData(null).features).toEqual([]);
    expect(faultData(corners.slice(0, 2)).features).toEqual([]);
    expect(faultData(corners).features[0]?.geometry).toEqual({
      type: "Polygon",
      coordinates: [corners.map((c) => [c.lon, c.lat])],
    });
  });
});

describe("pointData", () => {
  it("names every port the new-simulation map draws", () => {
    const names = pointData(STATIONS).features.map((f) => f.properties?.name as string);
    expect(names).toContain("Callao");
    expect(names.every((n) => n.length > 0)).toBe(true);
  });
});
