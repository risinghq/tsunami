<script lang="ts">
  import { onMount } from "svelte";
  import { Map as MapLibre, Marker, NavigationControl, setWorkerUrl } from "maplibre-gl";
  import type { GeoJSONSource, ImageSource } from "maplibre-gl";
  import workerUrl from "maplibre-gl/dist/maplibre-gl-worker.mjs?worker&url";
  import "maplibre-gl/dist/maplibre-gl.css";
  import type { FeatureCollection } from "geojson";

  import DotSpinner from "./ui/DotSpinner.svelte";

  export interface Corner {
    lat: number;
    lon: number;
  }

  /** A painted grid and the lon, lat of its NW, NE, SE and SW image corners. */
  export interface GridImage {
    image: ImageData;
    corners: ImageSource["coordinates"];
  }

  let {
    lat = $bindable(-20.5),
    lon = $bindable(-70.5),
    faultCorners = null,
    grid = null,
    points = [],
    onpointer,
    interactive = true,
    zoom = 4,
    class: klass = "",
  }: {
    lat?: number | null;
    lon?: number | null;
    faultCorners?: Corner[] | null;
    /** Drawn under the fault; the view fits it the first time it arrives. */
    grid?: GridImage | null;
    points?: Corner[];
    /** The point under the pointer, or null when the pointer leaves the map. */
    onpointer?: (point: Corner | null) => void;
    /** Click or drag the marker to move the epicenter. */
    interactive?: boolean;
    zoom?: number;
    class?: string;
  } = $props();

  let container: HTMLDivElement;
  let map: MapLibre | undefined;
  let marker: Marker | undefined;
  let ready = $state(false);
  let failed = $state(false);

  const empty: FeatureCollection = { type: "FeatureCollection", features: [] };
  let fitted = false;

  function pointData(): FeatureCollection {
    return {
      type: "FeatureCollection",
      features: points.map((p) => ({
        type: "Feature",
        properties: {},
        geometry: { type: "Point", coordinates: [p.lon, p.lat] },
      })),
    };
  }

  function showGrid(next: GridImage | null) {
    if (!map) return;
    const source = map.getSource<ImageSource>("grid");
    if (!next) {
      if (source) {
        map.removeLayer("grid");
        map.removeSource("grid");
      }
      return;
    }
    const coordinates = next.corners;
    if (source) {
      source.updateImage({ image: next.image, coordinates });
    } else {
      map.addSource("grid", { type: "image", coordinates });
      map.addLayer(
        { id: "grid", type: "raster", source: "grid", paint: { "raster-fade-duration": 0 } },
        "fault-fill",
      );
      map.getSource<ImageSource>("grid")?.updateImage({ image: next.image });
    }
    if (!fitted) {
      fitted = true;
      const [[west, north], , [east, south]] = next.corners;
      map.fitBounds([west, south, east, north], { padding: 16, duration: 0 });
    }
  }

  function faultData(): FeatureCollection {
    if (!faultCorners || faultCorners.length < 3) return empty;
    const ring = faultCorners.map((c) => [c.lon, c.lat]);
    return {
      type: "FeatureCollection",
      features: [
        { type: "Feature", properties: {}, geometry: { type: "Polygon", coordinates: [ring] } },
      ],
    };
  }

  function addLayers(target: MapLibre, accent: string) {
    target.addSource("fault", { type: "geojson", data: faultData() });
    target.addLayer({
      id: "fault-fill",
      type: "fill",
      source: "fault",
      paint: { "fill-color": accent, "fill-opacity": 0.2 },
    });
    target.addLayer({
      id: "fault-line",
      type: "line",
      source: "fault",
      paint: { "line-color": accent, "line-width": 2 },
    });
    target.addSource("points", { type: "geojson", data: pointData() });
    target.addLayer({
      id: "points",
      type: "circle",
      source: "points",
      paint: {
        "circle-radius": 4,
        "circle-color": "#ffffff",
        "circle-stroke-color": "#1a1a1a",
        "circle-stroke-width": 1.5,
      },
    });
  }

  /** A muted OpenFreeMap basemap that follows the page theme, so the forecast colours carry the map. */
  function basemapStyle(): string {
    const dark = matchMedia("(prefers-color-scheme: dark)").matches;
    return `https://tiles.openfreemap.org/styles/${dark ? "dark" : "positron"}`;
  }

  onMount(() => {
    setWorkerUrl(workerUrl);
    const accent = getComputedStyle(document.documentElement).getPropertyValue("--tide-100").trim();
    const start: [number, number] = [lon ?? -70.5, lat ?? -20.5];

    map = new MapLibre({
      container,
      style: basemapStyle(),
      center: start,
      zoom,
      cooperativeGestures: true,
    });
    map.addControl(new NavigationControl({ showCompass: false }), "top-right");
    marker = new Marker({ color: accent, draggable: interactive }).setLngLat(start).addTo(map);

    function moveTo(point: { lng: number; lat: number }) {
      lon = Number(point.lng.toFixed(2));
      lat = Number(point.lat.toFixed(2));
    }

    if (interactive) {
      map.on("click", (e) => moveTo(e.lngLat.wrap()));
      marker.on("dragend", () => moveTo(marker!.getLngLat().wrap()));
    }

    map.on("error", () => {
      if (!ready) failed = true;
    });

    map.on("load", () => {
      addLayers(map!, accent);
      ready = true;
    });

    // A touch screen has no hover, so a tap also reads the point.
    for (const event of ["mousemove", "click"] as const) {
      map.on(event, (e) => {
        const point = e.lngLat.wrap();
        onpointer?.({ lon: point.lng, lat: point.lat });
      });
    }
    map.on("mouseout", () => onpointer?.(null));

    return () => map?.remove();
  });

  $effect(() => {
    if (lon !== null && lat !== null) marker?.setLngLat([lon, lat]);
  });

  $effect(() => {
    const data = faultData();
    if (ready) map?.getSource<GeoJSONSource>("fault")?.setData(data);
  });

  $effect(() => {
    const data = pointData();
    if (ready) map?.getSource<GeoJSONSource>("points")?.setData(data);
  });

  $effect(() => {
    const next = grid;
    if (ready) showGrid(next);
  });
</script>

<div class="frame {klass}">
  <!-- maplibre-gl.css is unlayered and sets position on its element, so size it from a wrapper. -->
  <div class="wrapper">
    <div bind:this={container} class="canvas" role="application" aria-label="Mapa del epicentro"></div>
  </div>
  {#if !ready}
    <div class="overlay t-body-md">
      {#if !failed}<DotSpinner />{/if}
      <p>
        {failed ? "No se pudo cargar el mapa. Las coordenadas se pueden escribir en el formulario." : "Cargando mapa…"}
      </p>
    </div>
  {/if}
</div>

<style>
  .frame {
    position: relative;
    overflow: hidden;
    border: 1px solid var(--border-faint);
    border-radius: 12px;
    background: var(--ink-alpha-4);
  }

  .wrapper {
    position: absolute;
    inset: 0;
  }

  .canvas {
    width: 100%;
    height: 100%;
  }

  .overlay {
    position: absolute;
    inset: 0;
    display: flex;
    flex-direction: column;
    align-items: center;
    justify-content: center;
    gap: 12px;
    padding-inline: 24px;
    color: var(--ink-alpha-64);
    text-align: center;
    pointer-events: none;
  }
</style>
