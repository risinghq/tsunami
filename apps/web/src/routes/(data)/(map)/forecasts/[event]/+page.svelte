<script lang="ts">
  import { invalidateAll } from "$app/navigation";
  import { onDestroy } from "svelte";

  import ArrivalTable from "#lib/components/ArrivalTable.svelte";
  import ForecastKey from "#lib/components/ForecastKey.svelte";
  import SourceDetails from "#lib/components/SourceDetails.svelte";
  import StationRecords from "#lib/components/StationRecords.svelte";
  import Alert from "#lib/components/ui/Alert.svelte";
  import ArrowIcon from "#lib/components/ui/ArrowIcon.svelte";
  import Disclosure from "#lib/components/ui/Disclosure.svelte";
  import Status from "#lib/components/ui/Status.svelte";
  import { formatDuration, portArrivals } from "#lib/arrivals.js";
  import type { Corner } from "#lib/forecast-grid.js";
  import {
    type ForecastGrids,
    type ForecastRecords,
    framesHeader,
    gridExtent,
    isForecast,
    loadFrames,
    loadGrids,
    readRecords,
  } from "#lib/forecast.js";
  import { ForecastView } from "#lib/forecast-view.svelte.js";
  import { formatCoordinates, formatInstant, formatMagnitude } from "#lib/format.js";
  import { getMapStage } from "#lib/map-stage.svelte.js";
  import { isInFlight } from "#lib/simulation-status.js";
  import { formatPeak, type StationRecord } from "#lib/station-records.js";
  import { mapPoints } from "#lib/stations.js";

  let { data } = $props();

  const event = $derived(data.forecast);
  const base = $derived(`/forecasts/${event.event}/files`);
  const files = $derived([...event.files].sort());
  const arrivals = $derived(event.travel_times ? portArrivals(event.travel_times, event.origin) : []);
  const faultCorners = $derived(
    event.calculation?.rectangle_corners.map((c) => ({ lat: c.lat, lon: c.lon })) ?? null,
  );

  // The quake service moves a forecast along on its own poll, so an open page
  // reloads until the job finishes.
  $effect(() => {
    if (!isInFlight(event.status)) return;
    const timer = setInterval(() => void invalidateAll(), 30_000);
    return () => clearInterval(timer);
  });

  // The forecast row carries the records, so they render with the page. Only the grids, megabytes
  // that colour the map, are fetched.
  const read = $derived.by((): { records: ForecastRecords | null; error: string | null } => {
    if (event.status !== "completed" || !isForecast(event.files)) return { records: null, error: null };
    try {
      return { records: readRecords(event.documents ?? {}), error: null };
    } catch (error) {
      return { records: null, error: (error as Error).message };
    }
  });
  const records = $derived(read.records);
  let grids = $state<ForecastGrids | null>(null);
  let gridError = $state<string | null>(null);
  const extent = $derived(gridExtent(event.documents ?? {}));

  // Primitives, so a reload with the same files does not fetch the grids again.
  const forecastBase = $derived(event.status === "completed" && isForecast(event.files) ? base : null);

  $effect(() => {
    grids = null;
    gridError = null;
    if (!forecastBase) return;
    let current = true;
    loadGrids(fetch, forecastBase, event.documents ?? {}).then(
      (loaded) => current && (grids = loaded),
      (error: Error) => current && (gridError = error.message),
    );
    return () => (current = false);
  });

  // A forecast from before the timelapse kept no frames, and the layer stays hidden.
  const frames = $derived.by(() => {
    const header = framesHeader(event.documents ?? {});
    const frameBase = forecastBase;
    if (!header || !frameBase || !event.files.includes("surface_frames")) return null;
    return { header, load: () => loadFrames(fetch, frameBase, header) };
  });

  const forecast = new ForecastView(() => ({ records, grids, frames }));

  onDestroy(
    getMapStage().show({
      get view() {
        return {
          lat: event.lat,
          lon: event.lon,
          faultCorners,
          grid: forecastBase ? forecast.image : null,
          extent,
          points: mapPoints(),
          interactive: false,
          zoom: 5,
          onpointer: (point: Corner | null) => (forecast.pointer = point),
        };
      },
      left: side,
      get right() {
        return forecastBase ? key : null;
      },
      rightFirst: true,
    }),
  );

  const firstStation = $derived(
    records?.stations.stations
      .filter((s) => s.arrival !== null)
      .reduce<StationRecord | null>((a, b) => (a === null || (b.arrival ?? 0) < (a.arrival ?? 0) ? b : a), null) ??
      null,
  );
  const peakStation = $derived(
    records?.stations.stations.reduce<StationRecord | null>((a, b) => (a === null || b.peak > a.peak ? b : a), null) ??
      null,
  );
  // A forecast's records and the travel-time table give arrivals by different methods; the
  // table shows only when the run kept no records.
  const hasArrivals = $derived(!records && arrivals.length > 0 && !!event.travel_times);
</script>

<svelte:head>
  <title>M {formatMagnitude(event.magnitude)} · Pronósticos · Tsunami</title>
</svelte:head>

{#snippet key()}
  <ForecastKey view={forecast} error={gridError} />
{/snippet}

{#snippet side()}
  <aside class="side" aria-labelledby="forecast-title">
    <header class="head">
      <a href="/forecasts" class="back t-body-sm"><ArrowIcon class="back-arrow" /> Pronósticos</a>
      <div class="title-row">
        <h1 id="forecast-title" class="t-h4">
          M {formatMagnitude(event.magnitude)}
          <span class="sr-only">en</span>
          <span class="coords t-body-md muted">{event.place}</span>
        </h1>
        <Status status={event.status} />
      </div>
      <p class="t-body-sm muted">
        {formatInstant(new Date(event.origin))} UTC · {formatCoordinates(event.lat, event.lon)}
      </p>
    </header>

    <Alert tone="info">
      Pronóstico automático; no es una alerta oficial. Las alertas de tsunami en el Perú las emite la DHN.
    </Alert>

    <dl class="facts t-body-md">
      <div>
        <dt class="muted">Magnitud</dt>
        <dd class="t-label-md num">{formatMagnitude(event.magnitude)} {event.magnitude_type}</dd>
      </div>
      <div>
        <dt class="muted">Profundidad</dt>
        <dd class="t-label-md num">{Math.round(event.depth)} km</dd>
      </div>
      <div>
        <dt class="muted">Falla</dt>
        <dd class="t-label-md num">
          {#if event.mechanism}
            {Math.round(event.mechanism.strike)}°/{Math.round(event.mechanism.dip)}°/{Math.round(
              event.mechanism.rake,
            )}°
          {:else}
            Provisional
          {/if}
        </dd>
      </div>
    </dl>
    <p class="t-body-sm muted">
      {#if event.fault === "usgs"}
        Rumbo, buzamiento y deslizamiento del tensor de momento del USGS.
      {:else}
        El USGS aún no publica el tensor de momento; la falla sale de la tabla de mecanismos focales y el
        pronóstico se repite cuando el tensor aparece.
      {/if}
    </p>

    {#if event.status === "failed"}
      <Alert tone="error" title="El pronóstico falló">
        No se generaron los resultados.
        {#if event.error}
          <Disclosure summary="Detalle técnico" variant="inset">
            <pre class="t-mono-xs trace">{event.error}</pre>
          </Disclosure>
        {/if}
      </Alert>
    {:else if isInFlight(event.status)}
      <p class="t-body-md muted">Calculando. Tarda unos minutos; la página se actualiza sola.</p>
    {/if}

    {#if read.error}
      <Alert tone="error">No se pudieron leer los registros: {read.error}</Alert>
    {/if}

    {#if firstStation || peakStation}
      <section aria-label="Resumen" class="results">
        {#if firstStation}
          <div class="figure">
            <span class="t-body-sm muted">Primera ola</span>
            <span class="t-h4 num">{formatDuration((firstStation.arrival ?? 0) / 60)}</span>
            <span class="t-body-sm">{firstStation.name}</span>
          </div>
        {/if}
        {#if peakStation}
          <div class="figure">
            <span class="t-body-sm muted">Altura máxima</span>
            <span class="t-h4 num">{formatPeak(peakStation)}</span>
            <span class="t-body-sm">{peakStation.name}</span>
          </div>
        {/if}
      </section>
    {:else if records}
      <p class="t-body-md">La ola no llega a ninguna estación.</p>
    {/if}

    {#if records}
      <section aria-labelledby="stations-title" class="part">
        <h2 id="stations-title" class="t-label-lg">Mareogramas</h2>
        <StationRecords records={records.stations} tides={records.tides} />
      </section>
    {/if}

    {#if hasArrivals && event.travel_times}
      <section aria-labelledby="arrivals-title" class="part">
        <h2 id="arrivals-title" class="t-label-lg">Llegada de la primera ola</h2>
        <ArrivalTable travelTimes={event.travel_times} origin={event.origin} />
      </section>
    {/if}

    {#if files.length > 0}
      <section aria-labelledby="files-title" class="part">
        <h2 id="files-title" class="t-label-lg">Archivos</h2>
        <Disclosure summary="Mapas, grillas y registros ({files.length})" variant="inset">
          <ul>
            {#each files as name (name)}
              <li><a href="{base}/{name}" class="other t-mono-xs" download>{name}</a></li>
            {/each}
          </ul>
        </Disclosure>
      </section>
    {/if}

    {#if event.calculation}
      <div class="part"><SourceDetails calculation={event.calculation} variant="inset" /></div>
    {/if}

    {#if !forecastBase}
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
    min-height: 32px;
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

  .part {
    display: flex;
    flex-direction: column;
    gap: 12px;
    padding-top: 24px;
    border-top: 1px solid var(--border-faint);
  }

  .facts > div {
    display: flex;
    justify-content: space-between;
    gap: 16px;
    padding-block: 8px;
    border-bottom: 1px solid var(--border-faint);
  }

  .facts > div:first-child {
    border-top: 1px solid var(--border-faint);
  }

  .results {
    display: flex;
    flex-wrap: wrap;
    gap: 12px;
  }

  .results .figure {
    flex: 1 1 auto;
  }

  .figure {
    display: flex;
    flex-direction: column;
    gap: 2px;
    padding: 12px;
    border: 1px solid var(--border-faint);
    border-radius: 8px;
  }

  .num {
    font-variant-numeric: tabular-nums;
    white-space: nowrap;
  }

  .trace {
    white-space: pre-wrap;
    overflow-wrap: anywhere;
  }

  .other {
    display: flex;
    min-height: 44px;
    align-items: center;
    transition: color 0.2s;
  }

  .other:hover {
    color: var(--tide-ink);
  }
</style>
