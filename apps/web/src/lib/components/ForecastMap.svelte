<script lang="ts">
  import Map, { type Corner, type GridImage } from "./Map.svelte";
  import { formatDuration } from "#lib/arrivals.js";
  import type { Forecast } from "#lib/forecast.js";
  import {
    ARRIVAL_RAMP,
    gridCorners,
    gridMax,
    gridQuantile,
    HEIGHT_RAMP,
    paintGrid,
    rampGradient,
    valueAt,
  } from "#lib/forecast-grid.js";
  import { formatHeight } from "#lib/format.js";

  let {
    forecast,
    lat,
    lon,
    faultCorners,
  }: { forecast: Forecast; lat: number; lon: number; faultCorners: Corner[] | null } = $props();

  type Layer = "height" | "arrival";
  let layer = $state<Layer>("height");

  // Heights: a few cells near the source dwarf the coast, so the scale tops at
  // the 99.5th percentile and the reader can raise it. Arrivals: the slider
  // is a clock, and cells the wave reaches later stay clear.
  const heightMax = $derived(gridMax(forecast.height));
  const arrivalMax = $derived(gridMax(forecast.arrival));
  let heightTop = $state(0);
  let arrivalTop = $state(0);
  $effect.pre(() => {
    heightTop = Math.max(gridQuantile(forecast.height, 0.995), 0.01);
    arrivalTop = arrivalMax;
  });

  const grid = $derived(layer === "height" ? forecast.height : forecast.arrival);
  const top = $derived(layer === "height" ? heightTop : arrivalTop);
  const ramp = $derived(layer === "height" ? HEIGHT_RAMP : ARRIVAL_RAMP);

  const image = $derived.by((): GridImage => {
    const pixels = paintGrid(grid, { ramp, top, clearAbove: layer === "arrival" });
    return {
      image: new ImageData(pixels, grid.header.width, grid.header.height),
      corners: gridCorners(grid.header),
    };
  });

  const points = $derived(forecast.stations.stations.map((s) => ({ lat: s.lat, lon: s.lon })));

  let pointer = $state<Corner | null>(null);
  const readout = $derived.by(() => {
    if (!pointer) return null;
    const value = valueAt(grid, pointer.lon, pointer.lat);
    if (value === null) return "Sin dato";
    return layer === "height" ? formatHeight(value) : formatDuration(value / 60);
  });

  function show(value: number): string {
    return layer === "height" ? formatHeight(value) : formatDuration(value / 60);
  }
</script>

<Map {lat} {lon} {faultCorners} grid={image} {points} onpointer={(p) => (pointer = p)} interactive={false} zoom={5} class="h-72 lg:h-[28rem]" />

<div class="controls">
  <div class="layers" role="radiogroup" aria-label="Capa del mapa">
    <label class="layer t-label-md" class:on={layer === "height"}>
      <input type="radio" bind:group={layer} value="height" />
      Altura máxima
    </label>
    <label class="layer t-label-md" class:on={layer === "arrival"}>
      <input type="radio" bind:group={layer} value="arrival" />
      Tiempo de arribo
    </label>
  </div>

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
    {readout ?? "Toque el mar o pase el puntero sobre él para leer el valor."}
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
    display: grid;
    grid-template-columns: 1fr 1fr;
    padding: 2px;
    border-radius: 8px;
    background: var(--ink-alpha-4);
  }

  .layer {
    display: flex;
    min-height: 36px;
    align-items: center;
    justify-content: center;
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
    outline: 2px solid var(--heat-100);
    outline-offset: 1px;
  }

  .layer input {
    position: absolute;
    opacity: 0;
    pointer-events: none;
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
    accent-color: var(--heat-100);
  }

  .readout {
    min-height: 1.5em;
    font-variant-numeric: tabular-nums;
  }
</style>
