<script lang="ts">
  import { invalidateAll } from "$app/navigation";

  import ArrivalTable from "#lib/components/ArrivalTable.svelte";
  import ForecastMap from "#lib/components/ForecastMap.svelte";
  import Map from "#lib/components/Map.svelte";
  import PageHeader from "#lib/components/PageHeader.svelte";
  import SectionLabel from "#lib/components/SectionLabel.svelte";
  import SourceDetails from "#lib/components/SourceDetails.svelte";
  import StationRecords from "#lib/components/StationRecords.svelte";
  import Alert from "#lib/components/ui/Alert.svelte";
  import Disclosure from "#lib/components/ui/Disclosure.svelte";
  import Status from "#lib/components/ui/Status.svelte";
  import { formatDuration, portArrivals } from "#lib/arrivals.js";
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
  import { formatCoordinates, formatInstant, formatMagnitude } from "#lib/format.js";
  import { isInFlight } from "#lib/simulation-status.js";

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
  const forecastError = $derived(read.error ?? gridError);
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

  const hasArrivals = $derived(arrivals.length > 0 && !!event.travel_times);
  const sectionCount = $derived((records ? 1 : 0) + (hasArrivals ? 1 : 0) + (files.length > 0 ? 1 : 0));
  const arrivalsIndex = $derived((records ? 1 : 0) + 1);
</script>

<svelte:head>
  <title>M {formatMagnitude(event.magnitude)} · Pronósticos · Tsunami</title>
</svelte:head>

<PageHeader titleClass="t-h2" back={{ href: "/forecasts", label: "Pronósticos" }}>
  {#snippet title()}
    M {formatMagnitude(event.magnitude)}
    <span class="muted place">· {event.place}</span>
  {/snippet}
  {#snippet description()}
    Sismo del {formatInstant(new Date(event.origin))} UTC · {formatCoordinates(event.lat, event.lon)}
  {/snippet}
  {#snippet actions()}
    <Status status={event.status} />
  {/snippet}
</PageHeader>

<div class="layout">
  <div class="main">
    <div class="block stack">
      <Alert tone="info">
        Pronóstico automático; no es una alerta oficial. Las alertas de tsunami en el Perú las emite la DHN.
      </Alert>

      <dl class="facts t-body-md">
        <div>
          <dt class="t-label-xs muted">Magnitud</dt>
          <dd class="t-h4 num">{formatMagnitude(event.magnitude)} {event.magnitude_type}</dd>
        </div>
        <div>
          <dt class="t-label-xs muted">Profundidad</dt>
          <dd class="t-h4 num">{Math.round(event.depth)} km</dd>
        </div>
        <div>
          <dt class="t-label-xs muted">Falla</dt>
          <dd class="t-h4 num">
            {#if event.mechanism}
              {Math.round(event.mechanism.strike)}° / {Math.round(event.mechanism.dip)}° /
              {Math.round(event.mechanism.rake)}°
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

      {#if forecastError}
        <Alert tone="error">No se pudieron leer los mapas: {forecastError}</Alert>
      {/if}
    </div>

    {#if records}
      <SectionLabel index={1} total={sectionCount} title="Estaciones" id="stations-title" />
      <section aria-labelledby="stations-title" class="block">
        <StationRecords records={records.stations} tides={records.tides} />
      </section>
    {/if}

    {#if hasArrivals && event.travel_times}
      <SectionLabel index={arrivalsIndex} total={sectionCount} title="Llegada de la primera ola" id="arrivals-title" />
      <section aria-labelledby="arrivals-title" class="block">
        <p class="t-h3 first">{arrivals[0].port} en {formatDuration(arrivals[0].minutes)}</p>
        <ArrivalTable travelTimes={event.travel_times} origin={event.origin} />
      </section>
    {/if}

    {#if files.length > 0}
      <SectionLabel index={sectionCount} total={sectionCount} title="Archivos" id="files-title" />
      <section aria-labelledby="files-title" class="others">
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
      <div class="source"><SourceDetails calculation={event.calculation} variant="inset" /></div>
    {/if}
  </div>

  <div class="mapcol">
    {#if records && forecastBase}
      <ForecastMap {records} {grids} {frames} {extent} error={gridError} lat={event.lat} lon={event.lon} {faultCorners} />
    {:else}
      <Map lat={event.lat} lon={event.lon} {faultCorners} interactive={false} zoom={5} class="h-60 lg:h-96" />
      <p class="t-body-sm muted caption">
        {faultCorners ? "Epicentro y plano de falla (rectángulo azul punteado)." : "Epicentro."}
      </p>
    {/if}
  </div>
</div>

<style>
  .layout {
    display: grid;
    grid-template-columns: minmax(0, 1fr);
  }

  .main {
    order: 1;
  }

  .mapcol {
    order: 2;
    padding: 16px;
    border-top: 1px solid var(--border-faint);
  }

  .caption {
    margin-top: 8px;
  }

  .muted {
    color: var(--ink-alpha-64);
  }

  .place {
    font-weight: 400;
  }

  .block {
    padding: 32px 16px;
  }

  .stack {
    display: flex;
    flex-direction: column;
    gap: 16px;
  }

  .facts {
    display: grid;
    grid-template-columns: repeat(3, minmax(0, 1fr));
    gap: 16px;
  }

  .facts dd {
    margin-top: 4px;
  }

  .trace {
    white-space: pre-wrap;
    overflow-wrap: anywhere;
  }

  .first {
    margin-bottom: 16px;
    font-weight: 450;
  }

  .others,
  .source {
    padding-inline: 16px;
    border-top: 1px solid var(--border-faint);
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

  @media (min-width: 640px) {
    .block,
    .others,
    .source {
      padding-inline: 32px;
    }

    .mapcol {
      padding: 24px 32px;
      border-top: 0;
    }
  }

  @media (min-width: 996px) {
    .layout {
      grid-template-columns: minmax(0, 1fr) 26rem;
    }

    .main {
      border-right: 1px solid var(--border-faint);
    }

    .mapcol {
      position: sticky;
      top: var(--header-offset);
      align-self: start;
      padding: 24px;
    }

    .block {
      padding-block: 40px;
    }
  }
</style>
