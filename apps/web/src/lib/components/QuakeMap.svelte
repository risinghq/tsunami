<script lang="ts">
  import Map, { type Corner, type GridImage } from "./Map.svelte";
  import { gridCorners, gridMax, paintGrid, rampGradient, valueAt } from "#lib/forecast-grid.js";
  import {
    formatAcceleration,
    formatIntensity,
    INTENSITY_RAMP,
    INTENSITY_TOP,
    type QuakeLayer,
    type QuakeLayerData,
    SHAKING_RAMP,
  } from "#lib/quakes.js";

  let {
    layers,
    layer = $bindable(),
    data,
    lat,
    lon,
  }: {
    layers: QuakeLayer[];
    layer: QuakeLayer;
    /** The chosen layer's grid and stations, or null while it loads. */
    data: QuakeLayerData | null;
    lat: number;
    lon: number;
  } = $props();

  const intensity = $derived(layer.grid === "mmi");

  // Intensity has a fixed scale, so maps of two events compare by colour.
  // Acceleration spans orders of magnitude between events, so its scale tops at
  // the event's own peak.
  const top = $derived(data ? (intensity ? INTENSITY_TOP : Math.max(gridMax(data.grid), 1e-6)) : 1);
  const ramp = $derived(intensity ? INTENSITY_RAMP : SHAKING_RAMP);

  const image = $derived.by((): GridImage | null => {
    if (!data) return null;
    const pixels = paintGrid(data.grid, { ramp, top, clearAbove: false });
    return {
      image: new ImageData(pixels, data.grid.header.width, data.grid.header.height),
      corners: gridCorners(data.grid.header),
    };
  });

  const points = $derived(data?.stations.map((s) => ({ lat: s.lat, lon: s.lon })) ?? []);

  function show(value: number): string {
    return intensity ? `${formatIntensity(value)} (${value.toFixed(1)})` : formatAcceleration(value);
  }

  let pointer = $state<Corner | null>(null);
  const readout = $derived.by(() => {
    if (!pointer || !data) return null;
    const value = valueAt(data.grid, pointer.lon, pointer.lat);
    return value === null ? "Sin dato" : show(value);
  });

  const DEGREES = Array.from({ length: 10 }, (_, i) => i + 1);
  function swatch(degree: number): string {
    const [r, g, b] = INTENSITY_RAMP.stops[degree];
    return `rgb(${r} ${g} ${b})`;
  }
</script>

<Map {lat} {lon} grid={image} {points} onpointer={(p) => (pointer = p)} interactive={false} zoom={6} class="h-72 lg:h-[28rem]" />

<div class="controls">
  {#if layers.length > 1}
    <div class="layers" role="radiogroup" aria-label="Capa del mapa">
      {#each layers as option (option.grid)}
        <label class="layer t-label-md" class:on={layer.grid === option.grid}>
          <input type="radio" name="quake-layer" checked={layer.grid === option.grid} onchange={() => (layer = option)} />
          {option.label}
        </label>
      {/each}
    </div>
  {/if}

  <div class="legend">
    {#if intensity}
      <div class="degrees t-mono-xs" aria-label="Escala de intensidad de Mercalli modificada, de I a X">
        {#each DEGREES as degree (degree)}
          <span style:background={swatch(degree)}>{formatIntensity(degree)}</span>
        {/each}
      </div>
    {:else}
      <div class="bar" style:background={rampGradient(ramp)}></div>
      <div class="ends t-mono-xs muted">
        <span>0</span>
        <span>{data ? formatAcceleration(top) : ""}</span>
      </div>
    {/if}
  </div>

  <p class="readout t-body-sm muted" aria-live="polite">
    {readout ?? "Toque el mapa o pase el puntero sobre él para leer el valor. Los puntos son las estaciones."}
  </p>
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

  .layers {
    display: flex;
    flex-wrap: wrap;
    padding: 2px;
    border-radius: 8px;
    background: var(--ink-alpha-4);
  }

  .layer {
    display: flex;
    min-height: 36px;
    flex: 1 0 auto;
    align-items: center;
    justify-content: center;
    padding-inline: 8px;
    border-radius: 6px;
    color: var(--ink-alpha-64);
    cursor: pointer;
  }

  .layer.on {
    background: var(--surface);
    box-shadow: var(--surface-shadow);
    color: var(--ink);
  }

  .layer:has(:focus-visible) {
    outline: 2px solid var(--tide-100);
    outline-offset: 1px;
  }

  .layer input {
    position: absolute;
    opacity: 0;
    pointer-events: none;
  }

  .degrees {
    display: grid;
    grid-template-columns: repeat(10, 1fr);
    overflow: hidden;
    border: 1px solid var(--border-faint);
    border-radius: 5px;
    color: #1a1a1a;
    text-align: center;
  }

  .degrees span {
    padding-block: 2px;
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

  .readout {
    min-height: 1.5em;
    font-variant-numeric: tabular-nums;
  }
</style>
