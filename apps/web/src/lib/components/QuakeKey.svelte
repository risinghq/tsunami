<script lang="ts">
  import MapLayers from "./MapLayers.svelte";
  import DotSpinner from "./ui/DotSpinner.svelte";
  import { rampGradient } from "#lib/forecast-grid.js";
  import { formatAcceleration, formatIntensity, INTENSITY_RAMP, type QuakeLayer } from "#lib/quakes.js";
  import type { QuakeView } from "#lib/quake-view.svelte.js";

  let {
    view,
    layers,
    layer = $bindable(),
    error = null,
  }: {
    view: QuakeView;
    layers: QuakeLayer[];
    layer: QuakeLayer;
    /** Why the grid could not be read. */
    error?: string | null;
  } = $props();

  const DEGREES = Array.from({ length: 10 }, (_, i) => i + 1);
  function swatch(degree: number): string {
    const [r, g, b] = INTENSITY_RAMP.stops[degree];
    return `rgb(${r} ${g} ${b})`;
  }
</script>

<div class="controls">
  {#if layers.length > 1}
    <MapLayers
      name="quake-layer"
      options={layers.map((l) => ({ value: l.grid, label: l.label }))}
      bind:value={() => layer.grid, (grid) => (layer = layers.find((l) => l.grid === grid) ?? layer)}
    />
  {/if}

  {#if view.loaded}
    {#if view.intensity}
      <div class="degrees t-mono-xs" aria-label="Escala de intensidad de Mercalli modificada, de I a X">
        {#each DEGREES as degree (degree)}
          <span style:background={swatch(degree)}>{formatIntensity(degree)}</span>
        {/each}
      </div>
    {:else}
      <div>
        <div class="bar" style:background={rampGradient(view.ramp)}></div>
        <div class="ends t-mono-xs muted">
          <span>0</span>
          <span>{formatAcceleration(view.top)}</span>
        </div>
      </div>
    {/if}

    <div class="t-body-sm">
      <p class="muted">Los puntos son las estaciones.</p>
      <p class="readout" class:muted={!view.readout} aria-live="polite">
        {view.readout ?? "Toque el mapa para leer el valor."}
      </p>
    </div>
  {:else if error}
    <p class="t-body-sm warn">No se pudo leer el mapa: {error}</p>
  {:else}
    <p class="pending t-body-sm muted" aria-live="polite"><DotSpinner /> Cargando la grilla…</p>
  {/if}
</div>

<style>
  .controls {
    display: flex;
    flex-direction: column;
    gap: 12px;
  }

  .muted {
    color: var(--ink-alpha-64);
  }

  .warn {
    color: var(--warn);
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

  /* The hint and the value each fit one line, so pointing at the map never resizes the card. */
  .readout {
    font-variant-numeric: tabular-nums;
  }

  /* The height of the loaded legend and readout, so the card keeps its size when the grid arrives. */
  .pending {
    display: flex;
    min-height: 76px;
    align-items: center;
    justify-content: center;
    gap: 8px;
  }
</style>
