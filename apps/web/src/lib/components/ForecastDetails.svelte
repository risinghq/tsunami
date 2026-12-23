<script lang="ts">
  import { invalidateAll } from "$app/navigation";
  import { onDestroy, type Snippet } from "svelte";

  import ArrivalTable from "#lib/components/ArrivalTable.svelte";
  import ForecastKey from "#lib/components/ForecastKey.svelte";
  import RunFiles from "#lib/components/run/RunFiles.svelte";
  import RunSummary from "#lib/components/run/RunSummary.svelte";
  import SourceDetails from "#lib/components/SourceDetails.svelte";
  import StationRecords from "#lib/components/StationRecords.svelte";
  import Alert from "#lib/components/ui/Alert.svelte";
  import Disclosure from "#lib/components/ui/Disclosure.svelte";
  import Status from "#lib/components/ui/Status.svelte";
  import { portArrivals } from "#lib/arrivals.js";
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
  import { triggerReason } from "#lib/events.js";
  import { ForecastView } from "#lib/forecast-view.svelte.js";
  import { formatCoordinates, formatInstant, formatMagnitude } from "#lib/format.js";
  import { getMapStage } from "#lib/map-stage.svelte.js";
  import type { ForecastDetail } from "#lib/schema/forecast.js";
  import { isInFlight } from "#lib/simulation-status.js";
  import { mapPoints } from "#lib/stations.js";

  /** `title` renders the event's heading, shared with the shaking tab. */
  let { forecast: event, title }: { forecast: ForecastDetail; title: Snippet } = $props();

  const base = $derived(`/files/forecasts/${event.event}`);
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

  const forecast = new ForecastView(() => ({ grids, frames }));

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
      head,
      left: side,
      get right() {
        return forecastBase ? key : null;
      },
    }),
  );

  // The catalogues correct an earthquake for hours; the forecast then runs on newer values than those
  // that queued it.
  const revised = $derived(
    !!event.trigger &&
      (formatMagnitude(event.trigger.magnitude) !== formatMagnitude(event.magnitude) ||
        Math.round(event.trigger.depth) !== Math.round(event.depth)),
  );
  // A forecast's records and the travel-time table give arrivals by different methods; the
  // table shows only when the run kept no records.
  const hasArrivals = $derived(!records && arrivals.length > 0 && !!event.travel_times);
</script>

{#snippet key()}
  <ForecastKey view={forecast} error={gridError} />
{/snippet}

{#snippet head()}
  <div class="side">
    {@render title()}
    <div class="meta">
      <p class="t-body-sm muted">
        {formatInstant(new Date(event.origin))} UTC · {Math.round(event.depth)} km de profundidad
      </p>
      {#if event.status !== "completed"}<Status status={event.status} />{/if}
    </div>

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

    {#if records || hasArrivals}
      <RunSummary stations={records?.stations.stations ?? null} {arrivals} forecast={!!records} />
    {/if}

    <Alert tone="info">
      Pronóstico automático; no es una alerta oficial. Las alertas de tsunami en el Perú las emite la DHN.
    </Alert>
  </div>
{/snippet}

{#snippet side()}
  <aside class="side" aria-labelledby="event-title">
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

    <section aria-labelledby="quake-title" class="part">
      <h2 id="quake-title" class="t-label-lg">El sismo y el cálculo</h2>
      {#if event.trigger}
        <p class="t-body-md">
          Se simuló porque {triggerReason(event.trigger)}.{#if revised}
            {" "}El cálculo usa datos más recientes del sismo:{/if}
        </p>
      {/if}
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
          <dt class="muted">Epicentro</dt>
          <dd class="t-label-md num">{formatCoordinates(event.lat, event.lon)}</dd>
        </div>
        {#if event.mechanism}
          <div>
            <dt class="muted">Rumbo de la falla</dt>
            <dd class="t-label-md num">{Math.round(event.mechanism.strike)}°</dd>
          </div>
          <div>
            <dt class="muted">Buzamiento</dt>
            <dd class="t-label-md num">{Math.round(event.mechanism.dip)}°</dd>
          </div>
          <div>
            <dt class="muted">Deslizamiento</dt>
            <dd class="t-label-md num">{Math.round(event.mechanism.rake)}°</dd>
          </div>
        {/if}
      </dl>
      <p class="t-body-sm muted">
        {#if event.fault === "usgs"}
          La falla sale del tensor de momento del USGS.
        {:else}
          La falla es provisional: sale de la tabla de mecanismos focales. El pronóstico se repite cuando el USGS
          publica el tensor de momento.
        {/if}
      </p>
      {#if event.calculation}<SourceDetails calculation={event.calculation} variant="inset" />{/if}
    </section>

    {#if files.length > 0}
      <section aria-labelledby="files-title" class="part">
        <h2 id="files-title" class="t-label-lg">Archivos</h2>
        <RunFiles {base} outputs={files} expiredAt={null} />
      </section>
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

  .meta {
    display: flex;
    align-items: flex-start;
    justify-content: space-between;
    gap: 12px;
  }

  .muted {
    color: var(--ink-alpha-64);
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

  .num {
    font-variant-numeric: tabular-nums;
    white-space: nowrap;
  }

  .trace {
    white-space: pre-wrap;
    overflow-wrap: anywhere;
  }
</style>
