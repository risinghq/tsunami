<script lang="ts">
  import { invalidateAll } from "$app/navigation";
  import { onDestroy } from "svelte";

  import ArrivalTable from "#lib/components/ArrivalTable.svelte";
  import ForecastKey from "#lib/components/ForecastKey.svelte";
  import FloodResults from "#lib/components/run/FloodResults.svelte";
  import RunFiles from "#lib/components/run/RunFiles.svelte";
  import RunProgress from "#lib/components/run/RunProgress.svelte";
  import RunSharing from "#lib/components/run/RunSharing.svelte";
  import RunSummary from "#lib/components/run/RunSummary.svelte";
  import SourceDetails from "#lib/components/SourceDetails.svelte";
  import StationRecords from "#lib/components/StationRecords.svelte";
  import Alert from "#lib/components/ui/Alert.svelte";
  import ArrowIcon from "#lib/components/ui/ArrowIcon.svelte";
  import Button from "#lib/components/ui/Button.svelte";
  import Disclosure from "#lib/components/ui/Disclosure.svelte";
  import Status from "#lib/components/ui/Status.svelte";
  import { portArrivals } from "#lib/arrivals.js";
  import type { Corner } from "#lib/forecast-grid.js";
  import { formatCoordinates, formatInstant, formatMagnitude, formatWhen } from "#lib/format.js";
  import { getMapStage } from "#lib/map-stage.svelte.js";
  import { RunView } from "#lib/run-view.svelte.js";
  import { mapPoints } from "#lib/stations.js";

  let { data, form } = $props();

  const params = $derived(data.sim.params);
  const reload = () => void invalidateAll();
  const run = new RunView(() => data.sim, reload);
  const live = $derived(run.live);

  const arrivals = $derived(live.travelTimes ? portArrivals(live.travelTimes, params.origin) : []);
  const faultCorners = $derived(
    live.calculation?.rectangle_corners.map((c) => ({ lat: c.lat, lon: c.lon })) ?? null,
  );

  // The key's card is kept from the first frame of a finished run, so the view does not shift
  // when the grids arrive.
  onDestroy(
    getMapStage().show({
      get view() {
        return {
          lat: params.lat0,
          lon: params.lon0,
          faultCorners,
          grid: run.hasGrids ? run.forecast.image : null,
          extent: run.extent,
          points: mapPoints(params.points),
          interactive: false,
          zoom: 5,
          onpointer: (point: Corner | null) => (run.forecast.pointer = point),
        };
      },
      head,
      left: side,
      get right() {
        return run.hasGrids ? key : null;
      },
    }),
  );

  const eventLabel = $derived(`Sismo del ${formatInstant(new Date(params.origin))} UTC`);
  const duration = $derived.by(() => {
    if (params.flood) return "Tarda de una a tres horas según la costa y el sismo, casi todo en la inundación.";
    return data.sim.model === "forecast" ? "Tarda unos minutos." : "Tarda unos 15 minutos.";
  });

  // A forecast's station records and the travel-time table both give arrivals, from different
  // methods. Show one source: the forecast's records when it ran, the travel times otherwise. A
  // DHN run draws the same map grids but keeps no station records.
  const expectsForecast = $derived(run.hasGrids && data.sim.model === "forecast");
</script>

<svelte:head>
  <title>Mw {formatMagnitude(params.Mw)} · Simulaciones · Tsunami</title>
  {#if data.sim.visibility !== "public"}<meta name="robots" content="noindex" />{/if}
</svelte:head>

{#snippet key()}
  <ForecastKey view={run.forecast} error={run.gridError} />
{/snippet}

{#snippet head()}
  <div class="side">
    <header class="head">
      {#if data.sim.owned}
        <a href="/simulations" class="back t-body-sm"><ArrowIcon class="back-arrow" /> Simulaciones</a>
      {:else}
        <a href="/gallery" class="back t-body-sm"><ArrowIcon class="back-arrow" /> Galería</a>
      {/if}
      <div class="title-row">
        <h1 id="sim-title" class="t-h4">
          Mw {formatMagnitude(params.Mw)}
          <span class="sr-only">en</span>
          <span class="coords t-body-md muted">{formatCoordinates(params.lat0, params.lon0)}</span>
        </h1>
        {#if !run.completed}<Status status={live.status} />{/if}
      </div>
      <p class="t-body-sm muted">
        {eventLabel} · creada
        <time datetime={data.sim.createdAt.toISOString()}>{formatWhen(data.sim.createdAt)}</time>
      </p>
    </header>

    {#if live.status === "failed"}
      <div class="stack">
        <Alert tone="error" title="La simulación falló">
          {live.details ?? "No se generaron los resultados."}
          {#if live.error}
            <Disclosure summary="Detalle técnico" variant="inset">
              <pre class="t-mono-xs trace">{live.error}</pre>
            </Disclosure>
          {/if}
        </Alert>
        {#if data.sim.owned}
          <div><Button href="/new?from={data.sim.id}">Intentar de nuevo</Button></div>
        {/if}
      </div>
    {:else if !run.finished}
      <RunProgress
        milestones={run.milestones}
        {duration}
        reconnecting={run.reconnecting}
        lostStream={run.lostStream}
        onretry={reload}
      />
    {:else if run.completed}
      <RunSummary
        stations={run.records?.stations.stations ?? null}
        {arrivals}
        forecast={expectsForecast}
      />
      {#if live.calculation}
        <p class="t-body-sm muted">{live.calculation.tsunami_warning}</p>
      {/if}
    {/if}
  </div>
{/snippet}

{#snippet side()}
  <aside class="side" aria-labelledby="sim-title">
    {#if run.completed}
      {#if run.error}
        <Alert tone="error">No se pudieron leer los mapas: {run.error}</Alert>
      {/if}
      <div><Button href="/new?from={data.sim.id}" variant="secondary">Repetir con otros datos</Button></div>
    {/if}

    {#if run.flood}
      <section aria-labelledby="flood-title" class="part">
        <FloodResults flood={run.flood} />
      </section>
    {/if}

    {#if run.records}
      <section aria-labelledby="stations-title" class="part">
        <h2 id="stations-title" class="t-label-lg">Mareogramas</h2>
        <StationRecords records={run.records.stations} tides={run.records.tides} />
      </section>
    {/if}

    {#if !expectsForecast && arrivals.length > 0 && live.travelTimes}
      <section aria-labelledby="arrivals-title" class="part">
        <h2 id="arrivals-title" class="t-label-lg">Llegada de la primera ola</h2>
        <ArrivalTable travelTimes={live.travelTimes} origin={params.origin} />
      </section>
    {/if}

    {#if run.completed}
      <section aria-labelledby="files-title" class="part">
        <h2 id="files-title" class="t-label-lg">Archivos</h2>
        <RunFiles
          base="/simulations/{data.sim.id}/outputs"
          outputs={live.outputs}
          expiredAt={data.sim.outputsExpiredAt}
        />
      </section>
    {/if}

    {#if live.calculation}
      <div class="part"><SourceDetails calculation={live.calculation} variant="inset" /></div>
    {/if}

    {#if data.sim.owned && run.completed}
      <section class="part">
        <RunSharing visibility={data.sim.visibility} error={form?.shareError} />
      </section>
    {/if}

    {#if !run.hasGrids}
      <p class="t-body-sm muted">
        {faultCorners ? "En el mapa: epicentro y plano de falla (rectángulo azul punteado)." : "En el mapa: epicentro."}
      </p>
    {/if}
  </aside>
{/snippet}

<style>
  .side {
    display: flex;
    flex-direction: column;
    gap: 24px;
  }

  .head {
    display: flex;
    flex-direction: column;
    gap: 6px;
  }

  .back {
    display: inline-flex;
    align-self: flex-start;
    align-items: center;
    gap: 6px;
    min-height: 44px;
    margin-block: -6px;
    color: var(--ink-alpha-64);
    transition: color 0.2s;
  }

  .back:hover {
    color: var(--ink);
  }

  .back :global(.back-arrow) {
    rotate: 180deg;
  }

  .title-row {
    display: flex;
    align-items: flex-start;
    justify-content: space-between;
    gap: 12px;
  }

  .muted {
    color: var(--ink-alpha-64);
  }

  .coords {
    display: block;
    margin-top: 2px;
    font-weight: 400;
  }

  .stack {
    display: flex;
    flex-direction: column;
    gap: 16px;
  }

  .part {
    display: flex;
    flex-direction: column;
    gap: 12px;
    padding-top: 24px;
    border-top: 1px solid var(--border-faint);
  }

  .trace {
    white-space: pre-wrap;
    overflow-wrap: anywhere;
  }
</style>
