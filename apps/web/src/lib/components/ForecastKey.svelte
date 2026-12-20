<script lang="ts">
  import MapLayers from "./MapLayers.svelte";
  import DotSpinner from "./ui/DotSpinner.svelte";
  import { formatDuration } from "#lib/arrivals.js";
  import { rampGradient } from "#lib/forecast-grid.js";
  import type { ForecastView } from "#lib/forecast-view.svelte.js";
  import { formatHeight } from "#lib/format.js";
  import { SURFACE_RAMP } from "#lib/surface-frames.js";

  let {
    view,
    error = null,
  }: {
    view: ForecastView;
    /** Why the grids could not be read. */
    error?: string | null;
  } = $props();
</script>

<div class="controls">
  <MapLayers
    name="forecast-layer"
    options={[
      ...(view.flooded ? [{ value: "flood" as const, label: "Inundación" }] : []),
      { value: "height", label: "Altura" },
      { value: "arrival", label: "Arribo" },
      ...(view.frames ? [{ value: "surface", label: "Evolución" }] : []),
    ]}
    bind:value={view.layer}
  />

  {#if view.layer === "surface"}
    {#if view.surface}
      <div class="legend">
        <div class="bar" style:background={rampGradient(SURFACE_RAMP)}></div>
        <div class="ends t-mono-xs muted">
          <span>−{formatHeight(view.frameMetres)}</span>
          <span>0</span>
          <span>+{formatHeight(view.frameMetres)}</span>
        </div>
      </div>

      <div class="player">
        <button
          type="button"
          class="play"
          aria-label={view.playing ? "Pausar" : "Reproducir"}
          onclick={() => (view.playing = !view.playing)}
        >
          {#if view.playing}
            <svg viewBox="0 0 16 16" aria-hidden="true"><path d="M4 3h3v10H4zM9 3h3v10H9z" /></svg>
          {:else}
            <svg viewBox="0 0 16 16" aria-hidden="true"><path d="M4 2.5v11l9-5.5z" /></svg>
          {/if}
        </button>
        <label class="scale t-body-sm">
          <span class="clock">
            {view.surfaceTime === 0
              ? "Al momento del sismo"
              : `${formatDuration(view.surfaceTime / 60)} después del sismo`}
          </span>
          <input
            type="range"
            min={0}
            max={view.surface.header.count - 1}
            step={1}
            bind:value={view.frame}
            oninput={() => (view.playing = false)}
            aria-valuetext={`${formatDuration(view.surfaceTime / 60)} después del sismo`}
          />
        </label>
      </div>

      <p class="readout t-body-sm muted" aria-live="polite">
        {view.readout ?? "Rojo: el mar sube. Azul: baja. Toque el mar para leer su altura."}
      </p>
    {:else if view.surfaceError}
      <p class="t-body-sm warn">No se pudo leer la evolución: {view.surfaceError}</p>
    {:else}
      <p class="pending t-body-sm muted" aria-live="polite"><DotSpinner /> Cargando la evolución…</p>
    {/if}
  {:else if view.grids}
    <div class="legend">
      <div class="bar" style:background={rampGradient(view.ramp)}></div>
      <div class="ends t-mono-xs muted">
        <span>{view.layer === "arrival" ? "0 min" : "0 m"}</span>
        <span>{view.show(view.top)}{view.layer !== "arrival" && view.top < view.max ? " o más" : ""}</span>
      </div>
    </div>

    {#if view.layer === "flood"}
      <label class="scale t-body-sm">
        <span>Tope de la escala</span>
        <input
          type="range"
          min={0.01}
          max={Math.max(view.floodMax, 0.01)}
          step={Math.max(view.floodMax / 200, 0.01)}
          bind:value={view.floodTop}
        />
      </label>
    {:else if view.layer === "height"}
      <label class="scale t-body-sm">
        <span>Tope de la escala</span>
        <input
          type="range"
          min={0.01}
          max={Math.max(view.heightMax, 0.01)}
          step={Math.max(view.heightMax / 200, 0.01)}
          bind:value={view.heightTop}
        />
      </label>
    {:else}
      <label class="scale t-body-sm">
        <span>Ola a los {formatDuration(view.arrivalTop / 60)}</span>
        <input type="range" min={0} max={view.arrivalMax} step={60} bind:value={view.arrivalTop} />
      </label>
    {/if}

    <p class="readout t-body-sm muted" aria-live="polite">
      {view.readout ??
        {
          flood: "El agua más profunda sobre la tierra. Toque la costa para leer su profundidad.",
          height: "La ola más alta en cada punto. Toque el mar para leer su altura.",
          arrival: "Cuándo llega la primera ola. Toque el mar para leer cuándo.",
        }[view.layer]}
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

  /* The height of the loaded legend, scale and readout, so a phone's in-flow panel keeps its size. */
  .pending {
    display: flex;
    min-height: 140px;
    align-items: center;
    justify-content: center;
    gap: 8px;
  }
</style>
