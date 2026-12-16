import type { ExpressionSpecification, Map as MapLibre } from "maplibre-gl";
import type { FeatureCollection } from "geojson";

import type { Corner } from "#lib/forecast-grid.js";
import type { MapPoint } from "#lib/map-stage.svelte.js";

const empty: FeatureCollection = { type: "FeatureCollection", features: [] };

export function pointData(points: readonly MapPoint[]): FeatureCollection {
  return {
    type: "FeatureCollection",
    features: points.map((p) => ({
      type: "Feature",
      properties: { name: p.name ?? "", own: p.own === true },
      geometry: { type: "Point", coordinates: [p.lon, p.lat] },
    })),
  };
}

export function faultData(corners: Corner[] | null): FeatureCollection {
  if (!corners || corners.length < 3) return empty;
  const ring = corners.map((c) => [c.lon, c.lat]);
  return {
    type: "FeatureCollection",
    features: [
      { type: "Feature", properties: {}, geometry: { type: "Polygon", coordinates: [ring] } },
    ],
  };
}

/** The basemap's first label layer: data goes under it so place names stay readable. */
function firstLabel(target: MapLibre): string | undefined {
  return target.getStyle().layers.find((l) => l.type === "symbol")?.id;
}

/** Place names in Spanish where OpenStreetMap has them, the local name otherwise. */
function spanishLabels(target: MapLibre) {
  const name: ExpressionSpecification = ["coalesce", ["get", "name:es"], ["get", "name"]];
  for (const layer of target.getStyle().layers) {
    if (layer.type === "symbol" && target.getLayoutProperty(layer.id, "text-field") !== undefined) {
      target.setLayoutProperty(layer.id, "text-field", name);
    }
  }
}

/** Adds the fault and point layers to a freshly loaded style, in its colours. */
export function addDataLayers(
  target: MapLibre,
  data: {
    accent: string;
    dark: boolean;
    faultCorners: Corner[] | null;
    points: readonly MapPoint[];
  },
) {
  spanishLabels(target);
  const below = firstLabel(target);
  target.addSource("fault", { type: "geojson", data: faultData(data.faultCorners) });
  const fill = { "fill-color": data.accent, "fill-opacity": 0.16 };
  target.addLayer({ id: "fault-fill", type: "fill", source: "fault", paint: fill }, below);
  const line = { "line-color": data.accent, "line-width": 1.5, "line-dasharray": [3, 2] };
  target.addLayer({ id: "fault-line", type: "line", source: "fault", paint: line }, below);
  target.addSource("points", { type: "geojson", data: pointData(data.points) });
  target.addLayer({
    id: "points",
    type: "circle",
    source: "points",
    paint: {
      "circle-radius": ["interpolate", ["linear"], ["zoom"], 4, 2.5, 8, 4.5],
      "circle-color": ["case", ["get", "own"], data.accent, "#ffffff"],
      "circle-stroke-color": "#1a1a1a",
      "circle-stroke-width": 1.25,
    },
  });
  // Collision detection drops a label that would overlap another, so dense coasts stay legible.
  target.addLayer({
    id: "point-names",
    type: "symbol",
    source: "points",
    layout: {
      "text-field": ["get", "name"],
      "text-font": ["Noto Sans Regular"],
      "text-size": 11,
      "text-anchor": "left",
      "text-offset": [0.7, 0],
      "text-optional": true,
    },
    paint: {
      "text-color": data.dark ? "#e8e8e8" : "#2a2a2a",
      "text-halo-color": data.dark ? "#1a1a1a" : "#ffffff",
      "text-halo-width": 1.25,
    },
  });
}
