<script lang="ts">
  import Map, { type Corner, type GridImage } from "./Map.svelte";
  import MapLayers from "./MapLayers.svelte";
  import DotSpinner from "./ui/DotSpinner.svelte";
  import { formatDuration } from "#lib/arrivals.js";
  import type { ForecastGrids, ForecastRecords } from "#lib/forecast.js";
  import {
    ARRIVAL_RAMP,
    gridCorners,
    gridMax,
    gridQuantile,
    HEIGHT_RAMP,
    mercatorRows,
    paintGrid,
    rampGradient,
    valueAt,
  } from "#lib/forecast-grid.js";
  import {
    type Frames,
    type FramesHeader,
    frameTop,
    frameValueAt,
    paintFrame,
    SURFACE_RAMP,
    topMetres,
  } from "#lib/surface-frames.js";
  import { formatHeight } from "#lib/format.js";
  import { prefersReducedMotion } from "svelte/motion";

  let {
    records,
    grids,
    frames = null,
    extent,
    error = null,
    lat,
    lon,
    faultCorners,
    padding,
    bleed = false,
    cooperative = true,
    mapClass = "h-72 lg:h-[28rem]",
    controlsClass = "",
  }: {
    /** The forecast model's station records; a DHN run has none, and the map draws no stations. */
    records: ForecastRecords | null;
    /** Null while the grids download; the map and stations show meanwhile. */
    grids: ForecastGrids | null;
    /** The run's sea-surface snapshots, fetched only when the reader opens them. Null when the run kept none. */
    frames?: { header: FramesHeader; load: () => Promise<Frames> } | null;
    /** The grids' area, known from their headers before the files arrive. */
    extent: GridImage["corners"] | null;
    /** Why the grids could not be read. */
    error?: string | null;
    lat: number;
    lon: number;
    faultCorners: Corner[] | null;
    /** Pixels covered by panels over the map. */
    padding?: { top: number; right: number; bottom: number; left: number };
    bleed?: boolean;
    cooperative?: boolean;
    /** The map and its controls are siblings, so a page can float the controls over the map. */
    mapClass?: string;
    controlsClass?: string;
  } = $props();

  type Layer = "height" | "arrival" | "surface";
  let layer = $state<Layer>("height");

  // The frames are megabytes, so they load the first time the reader opens them, and play at once
  // unless the reader asked for less motion.
  let surface = $state<Frames | null>(null);
  let surfaceError = $state<string | null>(null);
  let frame = $state(0);
  let playing = $state(false);
  let requested = false;
  $effect(() => {
    if (layer !== "surface" || requested || !frames) return;
    requested = true;
    void loadSurface(frames.load);
  });

  async function loadSurface(load: () => Promise<Frames>) {
    try {
      surface = await load();
      playing = !prefersReducedMotion.current;
    } catch (failure) {
      surfaceError = failure instanceof Error ? failure.message : String(failure);
    }
  }

  // About eight frames a second: a two-hour run of 5-minute frames plays in three seconds, a long
  // one of 120 frames in fifteen. The last frame holds a beat before the loop starts again.
  const FRAME_MS = 125;
  $effect(() => {
    if (!playing || layer !== "surface" || !surface) return;
    const count = surface.header.count;
    let wait = 0;
    const timer = setInterval(() => {
      if (frame < count - 1) frame++;
      else if (++wait > 6) {
        wait = 0;
        frame = 0;
      }
    }, FRAME_MS);
    return () => clearInterval(timer);
  });
  const surfaceRows = $derived(surface ? mercatorRows(surface.header) : null);
  const surfaceTime = $derived(surface ? surface.header.time[frame] : 0);
  const frameTopByte = $derived(surface ? frameTop(surface, frame) : 2);
  const frameMetres = $derived(surface ? topMetres(surface.header, frameTopByte) : 0);

  // Heights: a few cells near the source dwarf the coast, so the scale tops at
  // the 99.5th percentile and the reader can raise it. Arrivals: the slider
  // is a clock, and cells the wave reaches later stay clear.
  const heightMax = $derived(grids ? gridMax(grids.height) : 0);
  const arrivalMax = $derived(grids ? gridMax(grids.arrival) : 0);
  let heightTop = $state(0);
  let arrivalTop = $state(0);
  $effect.pre(() => {
    if (!grids) return;
    heightTop = Math.max(gridQuantile(grids.height, 0.995), 0.01);
    arrivalTop = arrivalMax;
  });

  const grid = $derived(
    grids && layer !== "surface" ? (layer === "height" ? grids.height : grids.arrival) : null,
  );
  const top = $derived(layer === "height" ? heightTop : arrivalTop);
  const ramp = $derived(layer === "height" ? HEIGHT_RAMP : ARRIVAL_RAMP);

  const image = $derived.by((): GridImage | null => {
    if (layer === "surface") {
      if (!surface || !surfaceRows) return null;
      const { width, height } = surface.header;
      const pixels = paintFrame(
        surface,
        frame,
        surfaceRows,
        new Uint8ClampedArray(width * height * 4),
        frameTopByte,
      );
      return { image: new ImageData(pixels, width, height), corners: gridCorners(surface.header) };
    }
    if (!grid) return null;
    // Seas the wave barely touches fade to clear, so 0 m does not paint the
    // whole basin the colour of a small wave.
    const fadeTo = Math.min(0.02, top / 4);
    const pixels =
      layer === "height"
        ? paintGrid(grid, { ramp, top, fade: [fadeTo / 4, fadeTo] })
        : paintGrid(grid, { ramp, top, clearAbove: true });
    return {
      image: new ImageData(pixels, grid.header.width, grid.header.height),
      corners: gridCorners(grid.header),
    };
  });

  const points = $derived(records?.stations.stations.map((s) => ({ lat: s.lat, lon: s.lon })) ?? []);

  let pointer = $state<Corner | null>(null);
  const readout = $derived.by(() => {
    if (pointer && layer === "surface" && surface) {
      const value = frameValueAt(surface, frame, pointer.lon, pointer.lat);
      return value === null ? "Sin dato" : `${value >= 0 ? "+" : "−"}${formatHeight(Math.abs(value))}`;
    }
    if (!pointer || !grid) return null;
    const value = valueAt(grid, pointer.lon, pointer.lat);
    if (value === null) return "Sin dato";
    return show(value);
  });

  function show(value: number): string {
    return layer === "height" ? formatHeight(value) : formatDuration(value / 60);
  }
</script>

<Map
  {lat}
  {lon}
  {faultCorners}
  grid={image}
  {extent}
  {points}
  {padding}
  {bleed}
  {cooperative}
  onpointer={(p) => (pointer = p)}
  interactive={false}
  zoom={5}
  class={mapClass}
/>

<div class="controls {controlsClass}">
  <MapLayers
    name="forecast-layer"
    options={[
      { value: "height", label: "Altura" },
      { value: "arrival", label: "Arribo" },
      ...(frames ? [{ value: "surface", label: "Evolución" }] : []),
    ]}
    bind:value={layer}
  />

  {#if layer === "surface"}
    {#if surface}
      <div class="legend">
        <div class="bar" style:background={rampGradient(SURFACE_RAMP)}></div>
        <div class="ends t-mono-xs muted">
          <span>−{formatHeight(frameMetres)}</span>
          <span>0</span>
          <span>+{formatHeight(frameMetres)}</span>
        </div>
      </div>

      <div class="player">
        <button
          type="button"
          class="play"
          aria-label={playing ? "Pausar" : "Reproducir"}
          onclick={() => (playing = !playing)}
        >
          {#if playing}
            <svg viewBox="0 0 16 16" aria-hidden="true"><path d="M4 3h3v10H4zM9 3h3v10H9z" /></svg>
          {:else}
            <svg viewBox="0 0 16 16" aria-hidden="true"><path d="M4 2.5v11l9-5.5z" /></svg>
          {/if}
        </button>
        <label class="scale t-body-sm">
          <span class="clock">
            {surfaceTime === 0 ? "Al momento del sismo" : `${formatDuration(surfaceTime / 60)} después del sismo`}
          </span>
          <input
            type="range"
            min={0}
            max={surface.header.count - 1}
            step={1}
            bind:value={frame}
            oninput={() => (playing = false)}
            aria-valuetext={`${formatDuration(surfaceTime / 60)} después del sismo`}
          />
        </label>
      </div>

      <p class="readout t-body-sm muted" aria-live="polite">
        {readout ?? "Rojo: el mar sube. Azul: baja. Toque el mar para leer su altura."}
      </p>
    {:else if surfaceError}
      <p class="t-body-sm warn">No se pudo leer la evolución: {surfaceError}</p>
    {:else}
      <p class="pending t-body-sm muted" aria-live="polite"><DotSpinner /> Cargando la evolución…</p>
    {/if}
  {:else if grids}
    <div class="legend">
      <div class="bar" style:background={rampGradient(ramp)}></div>
      <div class="ends t-mono-xs muted">
        <span>{layer === "height" ? "0 m" : "0 min"}</span>
        <span>{show(top)}{layer === "height" && top < heightMax ? " o más" : ""}</span>
      </div>
    </div>

    {#if layer === "height"}
      <label class="scale t-body-sm">
        <span>Tope de la escala</span>
        <input
          type="range"
          min={0.01}
          max={Math.max(heightMax, 0.01)}
          step={Math.max(heightMax / 200, 0.01)}
          bind:value={heightTop}
        />
      </label>
    {:else}
      <label class="scale t-body-sm">
        <span>Ola a los {formatDuration(arrivalTop / 60)}</span>
        <input type="range" min={0} max={arrivalMax} step={60} bind:value={arrivalTop} />
      </label>
    {/if}

    <p class="readout t-body-sm muted" aria-live="polite">
      {readout ??
        (layer === "height"
          ? "La ola más alta en cada punto. Toque el mar para leer su altura."
          : "Cuándo llega la primera ola. Toque el mar para leer cuándo.")}
    </p>
  {:else if error}
    <p class="t-body-sm warn">No se pudieron leer los mapas: {error}</p>
  {:else}
    <!-- Holds the height of the legend, scale and readout, so the card does not grow when they arrive. -->
    <p class="pending t-body-sm muted" aria-live="polite"><DotSpinner /> Cargando la grilla…</p>
  {/if}
</div>

<style>
  .controls {
    display: flex;
    flex-direction: column;
    gap: 12px;
    margin-top: 12px;
  }

  .muted {
    color: var(--ink-alpha-64);
  }

  .warn {
    color: var(--warn);
  }

  .bar {
    height: 10px;
    border-radius: 5px;
  }

  .ends {
    display: flex;
    justify-content: space-between;
    margin-top: 4px;
  }

  .scale {
    display: flex;
    flex-direction: column;
    gap: 4px;
  }

  .scale input {
    width: 100%;
    accent-color: var(--tide-100);
  }

  .player {
    display: flex;
    align-items: flex-end;
    gap: 12px;
  }

  .player .scale {
    flex: 1;
  }

  .clock {
    font-variant-numeric: tabular-nums;
  }

  .play {
    display: grid;
    width: 32px;
    height: 32px;
    flex: none;
    place-items: center;
    border: 0;
    border-radius: 8px;
    background: var(--ink-alpha-4);
    color: var(--ink);
    cursor: pointer;
    transition: background-color 150ms;
  }

  .play:hover {
    background: var(--ink-alpha-7);
  }

  .play:focus-visible {
    outline: 2px solid var(--tide-100);
    outline-offset: 2px;
  }

  .play svg {
    width: 14px;
    height: 14px;
    fill: currentColor;
  }

  .readout {
    min-height: 1.5em;
    font-variant-numeric: tabular-nums;
  }

  .pending {
    display: flex;
    min-height: 118px;
    align-items: center;
    justify-content: center;
    gap: 8px;
  }
</style>
