<script lang="ts">
  import { onMount, untrack } from "svelte";
  import { Map as MapLibre, Marker, setWorkerUrl } from "maplibre-gl";
  import type { ExpressionSpecification, GeoJSONSource, ImageSource } from "maplibre-gl";
  import workerUrl from "maplibre-gl/dist/maplibre-gl-worker.mjs?worker&url";
  import "maplibre-gl/dist/maplibre-gl.css";
  import type { FeatureCollection } from "geojson";

  import DotSpinner from "./ui/DotSpinner.svelte";

  import type { Corner, GridImage } from "#lib/forecast-grid.js";

  let {
    lat = -20.5,
    lon = -70.5,
    faultCorners = null,
    grid = null,
    extent = null,
    points = [],
    onpointer,
    onplace,
    interactive = true,
    zoom = 4,
    bleed = false,
    cooperative = true,
    padding = { top: 0, right: 0, bottom: 0, left: 0 },
    class: klass = "",
  }: {
    lat?: number | null;
    lon?: number | null;
    faultCorners?: Corner[] | null;
    /** Drawn under the fault; the view fits it the first time it arrives. */
    grid?: GridImage | null;
    /** The area the view frames from its first frame, so a grid that arrives later does not move it. */
    extent?: GridImage["corners"] | null;
    points?: Corner[];
    /** The point under the pointer, or null when the pointer leaves the map. */
    onpointer?: (point: Corner | null) => void;
    /** The point the reader placed the epicentre at, by a click or by dragging the marker. */
    onplace?: (point: Corner) => void;
    /** Click or drag the marker to move the epicenter. */
    interactive?: boolean;
    zoom?: number;
    /** Edge to edge, with no frame, for a map that fills its page. */
    bleed?: boolean;
    /** Wheel zoom needs Ctrl, so a page that scrolls past the map keeps scrolling. */
    cooperative?: boolean;
    /** Pixels covered by panels over the map; centring keeps the epicentre clear of them. */
    padding?: { top: number; right: number; bottom: number; left: number };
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

  /** The basemap's first label layer: data goes under it so place names stay readable. */
  function firstLabel(target: MapLibre): string | undefined {
    return target.getStyle().layers.find((l) => l.type === "symbol")?.id;
  }

  function fitGrid(target: MapLibre, corners: GridImage["corners"]) {
    const [[west, north], , [east, south]] = corners;
    target.fitBounds([west, south, east, north], { padding: 16, duration: 0 });
  }

  function showGrid(target: MapLibre, next: GridImage | null) {
    const source = target.getSource<ImageSource>("grid");
    if (!next) {
      if (source) {
        target.removeLayer("grid");
        target.removeSource("grid");
      }
      // The next grid is another run's, so it fits again.
      fitted = false;
      return;
    }
    if (source) {
      source.updateImage({ image: next.image, coordinates: next.corners });
    } else {
      target.addSource("grid", { type: "image", coordinates: next.corners });
      // Linear resampling blends the model's cells, which nearest-neighbour
      // would draw as hard squares at coastal zoom.
      const paint = { "raster-fade-duration": 0, "raster-resampling": "linear", "raster-opacity": 0.85 } as const;
      target.addLayer({ id: "grid", type: "raster", source: "grid", paint }, "fault-fill");
      target.getSource<ImageSource>("grid")?.updateImage({ image: next.image });
    }
    if (!fitted && !extent) {
      fitted = true;
      fitGrid(target, next.corners);
    }
  }

  /** What the view frames: the given extent, else the grid once it arrives. */
  function framed(): GridImage["corners"] | null {
    return extent ?? grid?.corners ?? null;
  }

  /** Place names in Spanish where OpenStreetMap has them, the local name otherwise. */
  function spanishLabels(target: MapLibre) {
    const name: ExpressionSpecification = ["coalesce", ["get", "name:es"], ["get", "name"]];
    for (const layer of target.getStyle().layers) {
      if (layer.type === "symbol" && target.getLayoutProperty(layer.id, "text-field")) {
        target.setLayoutProperty(layer.id, "text-field", name);
      }
    }
  }

  /** Adds the data layers; runs again after a theme change swaps the style. */
  function addLayers(target: MapLibre, accent: string) {
    spanishLabels(target);
    const below = firstLabel(target);
    target.addSource("fault", { type: "geojson", data: faultData() });
    const fill = { "fill-color": accent, "fill-opacity": 0.16 };
    target.addLayer({ id: "fault-fill", type: "fill", source: "fault", paint: fill }, below);
    const line = { "line-color": accent, "line-width": 1.5, "line-dasharray": [3, 2] };
    target.addLayer({ id: "fault-line", type: "line", source: "fault", paint: line }, below);
    target.addSource("points", { type: "geojson", data: pointData() });
    target.addLayer({
      id: "points",
      type: "circle",
      source: "points",
      paint: {
        "circle-radius": ["interpolate", ["linear"], ["zoom"], 4, 2.5, 8, 4.5],
        "circle-color": "#ffffff",
        "circle-stroke-color": "#1a1a1a",
        "circle-stroke-width": 1.25,
      },
    });
    showGrid(target, grid);
  }

  const scheme = () => matchMedia("(prefers-color-scheme: dark)");

  /** A muted OpenFreeMap basemap that follows the page theme, so the data colours carry the map. */
  function basemapStyle(): string {
    return `https://tiles.openfreemap.org/styles/${scheme().matches ? "dark" : "positron"}`;
  }

  function epicentre(): HTMLElement {
    const element = document.createElement("div");
    element.className = "epicentre";
    element.innerHTML = '<span class="halo"></span><span class="dot"></span>';
    element.setAttribute("role", "img");
    element.setAttribute("aria-label", "Epicentro");
    return element;
  }

  function wireInput(target: MapLibre, pin: Marker) {
    // The map outlives a page, so the handlers read `interactive` when they fire.
    function moveTo(point: { lng: number; lat: number }) {
      if (!interactive) return;
      onplace?.({ lon: Number(point.lng.toFixed(2)), lat: Number(point.lat.toFixed(2)) });
    }
    target.on("click", (e) => moveTo(e.lngLat.wrap()));
    pin.on("dragend", () => moveTo(pin.getLngLat().wrap()));
    // A touch screen has no hover, so a tap also reads the point.
    for (const event of ["mousemove", "click"] as const) {
      target.on(event, (e) => {
        const point = e.lngLat.wrap();
        onpointer?.({ lon: point.lng, lat: point.lat });
      });
    }
    target.on("mouseout", () => onpointer?.(null));
  }

  onMount(() => {
    setWorkerUrl(workerUrl);
    const accent = getComputedStyle(document.documentElement).getPropertyValue("--tide-100").trim();
    const start: [number, number] = [lon ?? -70.5, lat ?? -20.5];
    const target = new MapLibre({
      container,
      style: basemapStyle(),
      center: start,
      zoom,
      cooperativeGestures: cooperative,
      attributionControl: { compact: true },
    });
    map = target;
    if (extent) {
      target.setPadding(padding);
      fitGrid(target, extent);
    }
    marker = new Marker({ element: epicentre(), draggable: interactive }).setLngLat(start).addTo(target);
    wireInput(target, marker);
    target.on("error", () => {
      if (!ready) failed = true;
    });
    target.on("style.load", () => {
      addLayers(target, accent);
      ready = true;
    });
    // Compact attribution opens itself once, when the style's credits first arrive. Fold it to its
    // "i" in the same task, before a paint, so the open box never shows and then collapses.
    const fold = () => {
      const open = container.querySelector(".maplibregl-compact-show");
      if (!open) return;
      open.classList.remove("maplibregl-compact-show");
      target.off("styledata", fold);
      target.off("sourcedata", fold);
    };
    target.on("styledata", fold);
    target.on("sourcedata", fold);
    const media = scheme();
    const restyle = () => target.setStyle(basemapStyle(), { diff: false });
    media.addEventListener("change", restyle);
    return () => {
      media.removeEventListener("change", restyle);
      target.remove();
    };
  });

  /** Returns to the framed area or the epicentre; a page that takes over the map calls it at once. */
  export function recentre(duration = 500) {
    if (!map) return;
    const area = framed();
    if (area) fitGrid(map, area);
    else if (lon !== null && lat !== null) map.flyTo({ center: [lon, lat], zoom, padding: { ...padding }, duration });
  }

  $effect(() => {
    if (lon !== null && lat !== null) marker?.setLngLat([lon, lat]);
  });

  $effect(() => {
    marker?.setDraggable(interactive);
  });

  // An area that arrives after the map is built is framed inside the current padding.
  $effect(() => {
    const area = extent;
    if (!map || !area) return;
    map.setPadding(untrack(() => ({ ...padding })));
    fitGrid(map, area);
  });

  $effect(() => {
    if (!map || !ready) return;
    if (cooperative) map.cooperativeGestures.enable();
    else map.cooperativeGestures.disable();
  });

  $effect(() => {
    const inset = { ...padding };
    if (!map || !ready) return;
    // A framed area fits again inside the new padding; untracked, so a repaint does not refit.
    const area = untrack(framed);
    if (area) {
      map.setPadding(inset);
      fitGrid(map, area);
    } else {
      map.easeTo({ padding: inset, duration: 300 });
    }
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
    if (ready && map) showGrid(map, next);
  });
</script>

<div class="frame {klass}" class:bleed>
  <!-- maplibre-gl.css is unlayered and sets position on its element, so size it from a wrapper. -->
  <div class="wrapper">
    <div bind:this={container} class="canvas" role="application" aria-label="Mapa del epicentro"></div>
  </div>
  {#if ready}
    <div class="zoom" role="group" aria-label="Zoom">
      <button type="button" aria-label="Acercar" onclick={() => map?.zoomIn({ duration: 300 })}>
        <svg viewBox="0 0 16 16" aria-hidden="true"><path d="M8 3v10M3 8h10" /></svg>
      </button>
      <button type="button" aria-label="Alejar" onclick={() => map?.zoomOut({ duration: 300 })}>
        <svg viewBox="0 0 16 16" aria-hidden="true"><path d="M3 8h10" /></svg>
      </button>
      <button type="button" aria-label="Volver a la vista inicial" onclick={() => recentre()}>
        <svg viewBox="0 0 16 16" aria-hidden="true"><circle cx="8" cy="8" r="4.5" /><path d="M8 1v3M8 12v3M1 8h3M12 8h3" /></svg>
      </button>
    </div>
  {:else}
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

  .frame.bleed {
    border: 0;
    border-radius: 0;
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

  .zoom {
    position: absolute;
    top: 12px;
    right: 12px;
    display: flex;
    flex-direction: column;
    overflow: hidden;
    border: 1px solid var(--border-faint);
    border-radius: 8px;
    background: var(--surface);
    box-shadow: var(--menu-shadow);
  }

  .zoom button {
    display: grid;
    width: 32px;
    height: 32px;
    place-items: center;
    color: var(--ink-alpha-64);
    transition:
      background-color 120ms,
      color 120ms;
  }

  .zoom button + button {
    border-top: 1px solid var(--border-faint);
  }

  .zoom button:hover {
    background: var(--ink-alpha-4);
    color: var(--ink);
  }

  .zoom button:active {
    background: var(--ink-alpha-7);
  }

  .zoom button:focus-visible {
    outline: 2px solid var(--tide-100);
    outline-offset: -2px;
  }

  .zoom svg {
    width: 16px;
    height: 16px;
    fill: none;
    stroke: currentColor;
    stroke-linecap: round;
    stroke-width: 1.5;
  }

  /* MapLibre builds the marker and attribution outside Svelte's scope. */
  .frame :global(.epicentre) {
    display: grid;
    width: 16px;
    height: 16px;
    place-items: center;
    cursor: inherit;
  }

  .frame :global(.epicentre .dot) {
    grid-area: 1 / 1;
    width: 14px;
    height: 14px;
    border: 2.5px solid #ffffff;
    border-radius: 50%;
    background: var(--tide-100);
    box-shadow: 0 1px 4px rgb(0 0 0 / 0.35);
  }

  .frame :global(.epicentre .halo) {
    grid-area: 1 / 1;
    width: 14px;
    height: 14px;
    border-radius: 50%;
    background: var(--tide-100);
    animation: pulse 2s cubic-bezier(0.2, 0.6, 0.3, 1) infinite;
  }

  @keyframes pulse {
    from {
      opacity: 0.5;
      transform: scale(1);
    }
    to {
      opacity: 0;
      transform: scale(4);
    }
  }

  @media (prefers-reduced-motion: reduce) {
    .frame :global(.epicentre .halo) {
      animation: none;
      opacity: 0.2;
      transform: scale(2);
    }
  }

  .frame :global(.maplibregl-ctrl-attrib) {
    margin: 0 8px 8px 0;
    border-radius: 6px;
    background: color-mix(in oklab, var(--surface) 85%, transparent);
    color: var(--ink-alpha-64);
    font-size: 11px;
  }

  .frame :global(.maplibregl-ctrl-attrib a) {
    color: inherit;
  }

  .frame :global(.maplibregl-ctrl-attrib-button) {
    width: 24px;
    height: 24px;
    border-radius: 6px;
  }

  /* The open box keeps the closed box's 24px height, so the button does not jump when clicked. */
  .frame :global(.maplibregl-ctrl-attrib.maplibregl-compact-show) {
    padding: 2px 28px 2px 8px;
    line-height: 20px;
  }

  @media (prefers-color-scheme: dark) {
    .frame :global(.maplibregl-ctrl-attrib-button) {
      filter: invert(1);
    }
  }
</style>
