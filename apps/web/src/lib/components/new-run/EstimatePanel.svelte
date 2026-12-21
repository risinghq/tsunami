<script lang="ts">
  import { formatDuration } from "#lib/arrivals.js";
  import ArrivalTable from "#lib/components/ArrivalTable.svelte";
  import SourceDetails from "#lib/components/SourceDetails.svelte";
  import Alert from "#lib/components/ui/Alert.svelte";
  import DotSpinner from "#lib/components/ui/DotSpinner.svelte";
  import type { EstimateView } from "#lib/estimate-view.svelte.js";
  import { STATIONS } from "#lib/stations.js";

  let { estimate }: { estimate: EstimateView } = $props();

  const shown = $derived(estimate.shown);
  const firstArrival = $derived(estimate.firstArrival);
</script>

<section aria-labelledby="estimate-title" aria-live="polite" class="estimate">
  <header class="estimate-head">
    <h2 id="estimate-title" class="t-label-md">Estimado</h2>
    {#if estimate.state === "loading"}
      <p class="t-body-sm muted calculating"><DotSpinner /> Calculando…</p>
    {/if}
  </header>

  {#if estimate.state === "incomplete"}
    <p class="t-body-sm muted">
      Cuando los datos del sismo estén completos verá aquí cuándo llegaría la ola a cada puerto.
    </p>
  {:else if shown && firstArrival}
    <div class="result" class:stale={estimate.stale}>
      {#key `${firstArrival.port}-${firstArrival.minutes}`}
        <p class="t-body-md swap">
          Primera llegada: <strong class="num">{firstArrival.port}</strong> en
          <strong class="num">{formatDuration(firstArrival.minutes)}</strong>
        </p>
      {/key}
      {#if shown.preview.calculation.tsunami_warning}
        <p class="t-body-sm muted warning">{shown.preview.calculation.tsunami_warning}</p>
      {/if}
      <div class="arrival-list">
        <ArrivalTable travelTimes={shown.preview.travel_times} origin={shown.input.origin} limit={5} />
      </div>
      <SourceDetails calculation={shown.preview.calculation} />
    </div>
  {:else if estimate.state === "loading"}
    <div class="skeleton" aria-hidden="true">
      <div class="bar wide-bar"></div>
      <div class="bar tall-bar"></div>
    </div>
  {/if}

  {#if estimate.state === "error"}
    <Alert tone="error">
      No se pudo calcular el estimado.
      <button type="button" class="retry" onclick={() => estimate.retry()}>Reintentar</button>
    </Alert>
  {/if}

  <p class="t-body-sm muted">
    Cubre los {STATIONS.length} puertos con mareógrafo de la costa peruana, en blanco en el mapa, y sus
    puntos propios, en color. <a href="/docs/resultados#puertos">Ver la lista</a>
  </p>
</section>

<style>
  .estimate {
    display: flex;
    flex-direction: column;
    gap: 12px;
  }

  .muted {
    color: var(--ink-alpha-64);
  }

  .estimate-head {
    display: flex;
    align-items: center;
    justify-content: space-between;
    gap: 12px;
  }

  .calculating {
    display: flex;
    align-items: center;
    gap: 8px;
  }

  /* The skeleton and the result share one height, so the card keeps its size when the
     estimate lands; the card is anchored at the bottom and would otherwise grow upward. */
  .result,
  .skeleton {
    min-height: 376px;
  }

  .result {
    transition: opacity 0.2s;
  }

  .result.stale {
    opacity: 0.6;
  }

  .swap {
    animation: swap-in 0.2s ease-out;
  }

  .warning {
    margin-top: 4px;
  }

  .warning::first-letter {
    text-transform: uppercase;
  }

  .arrival-list {
    margin-top: 12px;
  }

  .skeleton {
    display: flex;
    flex-direction: column;
    gap: 8px;
  }

  .bar {
    height: 20px;
    border-radius: 6px;
    background: linear-gradient(90deg, var(--ink-alpha-4) 40%, var(--ink-alpha-7) 50%, var(--ink-alpha-4) 60%);
    background-size: 200% 100%;
    animation: shimmer 1.6s linear infinite;
  }

  .wide-bar {
    width: 75%;
  }

  .tall-bar {
    height: 96px;
  }

  .retry {
    color: var(--tide-ink);
    font-weight: 450;
  }

  .retry:hover {
    text-decoration: underline;
  }

  @keyframes swap-in {
    from {
      opacity: 0;
      filter: blur(2px);
      transform: translateX(10px);
    }
  }

  @keyframes shimmer {
    from {
      background-position-x: 100%;
    }

    to {
      background-position-x: -100%;
    }
  }

  @media (prefers-reduced-motion: reduce) {
    .bar {
      animation: none;
    }
  }
</style>
