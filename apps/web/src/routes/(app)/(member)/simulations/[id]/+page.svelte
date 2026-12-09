<script lang="ts">
  import { enhance } from "$app/forms";
  import { invalidateAll } from "$app/navigation";
  import type { Calculation, TravelTimes } from "@tsdhn/api-client";

  import ArrivalTable from "#lib/components/ArrivalTable.svelte";
  import ForecastMap from "#lib/components/ForecastMap.svelte";
  import Map from "#lib/components/Map.svelte";
  import PageHeader from "#lib/components/PageHeader.svelte";
  import ScrambleText from "#lib/components/ScrambleText.svelte";
  import SectionLabel from "#lib/components/SectionLabel.svelte";
  import SourceDetails from "#lib/components/SourceDetails.svelte";
  import StationRecords from "#lib/components/StationRecords.svelte";
  import Alert from "#lib/components/ui/Alert.svelte";
  import ArrowIcon from "#lib/components/ui/ArrowIcon.svelte";
  import Button from "#lib/components/ui/Button.svelte";
  import Disclosure from "#lib/components/ui/Disclosure.svelte";
  import Status from "#lib/components/ui/Status.svelte";
  import { formatDuration, portArrivals } from "#lib/arrivals.js";
  import { type Forecast, isForecast, loadForecast } from "#lib/forecast.js";
  import type { StationRecord } from "#lib/station-records.js";
  import {
    formatCoordinates,
    formatDate,
    formatHeight,
    formatInstant,
    formatMagnitude,
    formatWhen,
  } from "#lib/format.js";
  import { followJob } from "#lib/job-stream.js";
  import { canResubmit, isFinished, progressOf } from "#lib/simulation-status.js";

  interface Job {
    status: string;
    details: string | null;
    step: string | null;
    stepIndex: number | null;
    totalSteps: number | null;
    calculation: Calculation | null;
    travelTimes: TravelTimes | null;
    error: string | null;
    outputs: string[];
  }

  let { data, form } = $props();

  const params = $derived(data.sim.params);

  function fromSnapshot(): Job {
    const sim = data.sim;
    return {
      status: sim.status,
      details: sim.details,
      step: sim.step,
      stepIndex: sim.stepIndex,
      totalSteps: sim.totalSteps,
      calculation: sim.calculation,
      travelTimes: sim.travelTimes,
      error: sim.error,
      outputs: sim.outputs,
    };
  }

  let live = $state<Job>(fromSnapshot());
  let reconnecting = $state(false);
  let lostStream = $state(false);

  const finished = $derived(isFinished(live.status));
  const progress = $derived(progressOf(live));
  const arrivals = $derived(live.travelTimes ? portArrivals(live.travelTimes, params.origin) : []);
  const faultCorners = $derived(
    live.calculation?.rectangle_corners.map((c) => ({ lat: c.lat, lon: c.lon })) ?? null,
  );

  const MAIN_OUTPUTS: [name: string, label: string, kind: string][] = [
    ["max_height_map", "Mapa de altura máxima", "PDF"],
    ["arrival_time_map", "Mapa de tiempos de arribo", "PDF"],
    ["mareogram", "Mareogramas por puerto", "SVG"],
  ];
  const OTHER_OUTPUTS: Record<string, [label: string, kind: string]> = {
    travel_times_csv: ["Tiempos de arribo", "CSV"],
    travel_times_json: ["Tiempos de arribo", "JSON"],
    max_height_grid: ["Grilla de altura máxima", "u16"],
    max_height_grid_header: ["Cabecera de la grilla de altura", "JSON"],
    arrival_time_grid: ["Grilla de tiempos de arribo", "u16"],
    arrival_time_grid_header: ["Cabecera de la grilla de arribo", "JSON"],
    station_records: ["Registros por estación", "JSON"],
    tides: ["Marea por estación", "JSON"],
    calculation: ["Parámetros de la fuente", "JSON"],
    input: ["Datos de entrada", "JSON"],
    runtime: ["Entorno de ejecución", "JSON"],
  };
  const mainNames = new Set(MAIN_OUTPUTS.map(([name]) => name));
  const mainFiles = $derived(MAIN_OUTPUTS.filter(([name]) => live.outputs.includes(name)));
  const otherFiles = $derived(
    live.outputs
      .filter((name) => !mainNames.has(name))
      .map((name) => ({ name, label: OTHER_OUTPUTS[name]?.[0] ?? name, kind: OTHER_OUTPUTS[name]?.[1] ?? "" })),
  );

  $effect(() => {
    const snapshot = fromSnapshot();
    live = snapshot;
    if (isFinished(snapshot.status) || canResubmit(snapshot.status)) return;

    const stop = followJob(`/simulations/${data.sim.id}/events`, {
      onFrame: (frame) => {
        live = {
          status: frame.status,
          details: frame.details,
          step: frame.step,
          stepIndex: frame.step_index,
          totalSteps: frame.total_steps,
          calculation: frame.calculation ?? live.calculation,
          travelTimes: frame.travel_times ?? live.travelTimes,
          error: frame.error,
          outputs: frame.outputs ?? [],
        };
      },
      onReconnecting: (value) => (reconnecting = value),
      onGaveUp: () => (lostStream = true),
      onFinished: () => void invalidateAll(),
    });
    return () => {
      stop();
      reconnecting = false;
      lostStream = false;
    };
  });

  let forecast = $state<Forecast | null>(null);
  let forecastError = $state<string | null>(null);

  // Primitives, so a new `live` object with the same outputs does not fetch again.
  const forecastBase = $derived(
    live.status === "completed" && !data.sim.outputsExpiredAt && isForecast(live.outputs)
      ? `/simulations/${data.sim.id}/outputs`
      : null,
  );
  const forecastTides = $derived(live.outputs.includes("tides"));

  $effect(() => {
    forecast = null;
    forecastError = null;
    if (!forecastBase) return;
    let current = true;
    loadForecast(fetch, forecastBase, forecastTides).then(
      (loaded) => current && (forecast = loaded),
      (error: Error) => current && (forecastError = error.message),
    );
    return () => (current = false);
  });

  const eventLabel = $derived(`Sismo del ${formatInstant(new Date(params.origin))} UTC`);

  // A forecast's station records and the travel-time table both give arrivals, from different
  // methods. Show one source: the forecast when it ran, the travel times otherwise.
  const expectsForecast = $derived(forecastBase !== null);
  const firstStation = $derived(
    forecast?.stations.stations
      .filter((s) => s.arrival !== null)
      .reduce<StationRecord | null>((a, b) => (a === null || (b.arrival ?? 0) < (a.arrival ?? 0) ? b : a), null) ??
      null,
  );
  const peakStation = $derived(
    forecast?.stations.stations.reduce<StationRecord | null>((a, b) => (a === null || b.peak > a.peak ? b : a), null) ??
      null,
  );

  const inProgress = $derived(!canResubmit(live.status) && live.status !== "failed" && !finished);
  const showResults = $derived(!canResubmit(live.status) && live.status === "completed");
  const hasArrivals = $derived(!expectsForecast && arrivals.length > 0 && !!live.travelTimes);
  // Number only the rendered sections.
  const sections = $derived(
    [
      inProgress ? "progress" : null,
      showResults ? "summary" : null,
      forecast ? "stations" : null,
      hasArrivals ? "arrivals" : null,
      showResults ? "files" : null,
    ].filter((name) => name !== null),
  );
  const indexOf = (name: string) => sections.indexOf(name) + 1;
</script>

<svelte:head>
  <title>Mw {formatMagnitude(params.Mw)} · Simulaciones · Tsunami</title>
</svelte:head>

<PageHeader titleClass="t-h2" back={{ href: "/simulations", label: "Simulaciones" }}>
  {#snippet title()}
    Mw {formatMagnitude(params.Mw)}
    <span class="muted coords">· {formatCoordinates(params.lat0, params.lon0)}</span>
  {/snippet}
  {#snippet description()}
    {eventLabel} · creada
    <time datetime={data.sim.createdAt.toISOString()}>{formatWhen(data.sim.createdAt)}</time>
  {/snippet}
  {#snippet actions()}
    <Status status={live.status} />
    {#if live.status === "completed"}
      <Button href="/new?from={data.sim.id}" variant="secondary">Repetir con otros datos</Button>
    {/if}
  {/snippet}
</PageHeader>

<div class="layout">
  <div class="main">
    {#if canResubmit(live.status)}
      <div class="block stack">
        <Alert tone="error" title="No se envió al servicio de cálculo">
          La simulación quedó guardada, pero el servicio no la recibió. Puede enviarla de nuevo.
          {#if live.error}
            <Disclosure summary="Detalle técnico" variant="inset">
              <pre class="t-mono-xs trace">{live.error}</pre>
            </Disclosure>
          {/if}
        </Alert>
        {#if form?.retryError}
          <Alert tone="error">{form.retryError}</Alert>
        {/if}
        <form method="POST" action="?/retry" use:enhance>
          <Button type="submit">Reintentar envío</Button>
        </form>
      </div>
    {:else if live.status === "failed"}
      <div class="block stack">
        <Alert tone="error" title="La simulación falló">
          No se generaron los resultados. Puede intentarlo de nuevo con los mismos datos.
          {#if live.error}
            <Disclosure summary="Detalle técnico" variant="inset">
              <pre class="t-mono-xs trace">{live.error}</pre>
            </Disclosure>
          {/if}
        </Alert>
        <div><Button href="/new?from={data.sim.id}">Intentar de nuevo</Button></div>
      </div>
    {:else if !finished}
      <SectionLabel index={indexOf("progress")} total={sections.length} title="Avance" id="progress-title" />
      <section aria-labelledby="progress-title" class="block">
        <div class="progress-head">
          <p class="t-h5"><ScrambleText text={progress.label} /></p>
          {#if progress.position}<span class="num t-body-sm muted">Paso {progress.position}</span>{/if}
        </div>
        <div
          class="track"
          role="progressbar"
          aria-label="Avance de la simulación"
          aria-valuemin={0}
          aria-valuemax={100}
          aria-valuenow={progress.percent ?? undefined}
        >
          <div
            class="fill"
            class:indeterminate={progress.percent === null}
            style:width={progress.percent === null ? undefined : `${progress.percent}%`}
          ></div>
        </div>
        <p class="t-body-sm muted progress-note">
          {data.sim.model === "forecast" ? "Tarda unos minutos." : "Tarda cerca de una hora."}
          Puede cerrar la página; el avance queda en Simulaciones.
          {#if reconnecting}<span class="warn"> Reconectando…</span>{/if}
          {#if lostStream}
            <span class="warn">
              Se perdió la conexión con el avance.
              <button type="button" class="retry" onclick={() => invalidateAll()}>Reintentar</button>
            </span>
          {/if}
        </p>
      </section>
    {:else if live.status === "completed"}
      <SectionLabel index={indexOf("summary")} total={sections.length} title="Resumen" id="summary-title" />
      <section aria-labelledby="summary-title" class="block summary">
        {#if expectsForecast}
          {#if firstStation}
            <p class="t-h3 first">{firstStation.name} en {formatDuration((firstStation.arrival ?? 0) / 60)}</p>
          {:else if forecast}
            <p class="t-h3 first">La ola no llega a ninguna estación</p>
          {/if}
          {#if peakStation}
            <p class="t-body-lg">Altura máxima de {formatHeight(peakStation.peak)} en {peakStation.name}.</p>
          {/if}
        {:else if arrivals.length > 0}
          <p class="t-h3 first">{arrivals[0].port} en {formatDuration(arrivals[0].minutes)}</p>
          <p class="t-body-lg">Primera ola a las {arrivals[0].clock} UTC.</p>
        {/if}
        {#if live.calculation}
          <p class="t-body-lg warning">{live.calculation.tsunami_warning}</p>
        {/if}
        {#if forecastError}
          <Alert tone="error">No se pudieron leer los mapas: {forecastError}</Alert>
        {/if}
      </section>
    {/if}

    {#if forecast}
      <SectionLabel index={indexOf("stations")} total={sections.length} title="Estaciones" id="stations-title" />
      <section aria-labelledby="stations-title" class="block">
        <StationRecords records={forecast.stations} tides={forecast.tides} />
      </section>
    {/if}

    {#if hasArrivals && live.travelTimes}
      <SectionLabel
        index={indexOf("arrivals")}
        total={sections.length}
        title="Llegada de la primera ola"
        id="arrivals-title"
      />
      <section aria-labelledby="arrivals-title" class="block">
        <ArrivalTable travelTimes={live.travelTimes} origin={params.origin} />
      </section>
    {/if}

    {#if showResults}
      <SectionLabel index={indexOf("files")} total={sections.length} title="Archivos" id="files-title" />
      <section aria-labelledby="files-title">
        {#if data.sim.outputsExpiredAt}
          <p class="t-body-md muted block">
            Los archivos de esta simulación se eliminaron el
            {formatDate(data.sim.outputsExpiredAt)}. Los parámetros y los tiempos de
            arribo se conservan.
          </p>
        {:else if mainFiles.length === 0 && otherFiles.length === 0}
          <p class="t-body-md muted block">La simulación terminó, pero no dejó archivos.</p>
        {:else}
          <ul class="files">
            {#each mainFiles as [name, label, kind] (name)}
              <li>
                <a href="/simulations/{data.sim.id}/outputs/{name}" class="file">
                  <span class="t-label-lg">{label}</span>
                  <span class="kind t-mono-xs">{kind}</span>
                  <ArrowIcon class="download" />
                </a>
              </li>
            {/each}
          </ul>
          {#if otherFiles.length > 0}
            <div class="others">
              <Disclosure summary="Otros archivos ({otherFiles.length})" variant="inset">
                <ul>
                  {#each otherFiles as file (file.name)}
                    <li>
                      <a href="/simulations/{data.sim.id}/outputs/{file.name}" class="other t-body-md">
                        {file.label}
                        <span class="kind t-mono-xs">{file.kind}</span>
                      </a>
                    </li>
                  {/each}
                </ul>
              </Disclosure>
            </div>
          {/if}
        {/if}
      </section>
    {/if}

    {#if live.calculation}
      <div class="source"><SourceDetails calculation={live.calculation} variant="inset" /></div>
    {/if}
  </div>

  <div class="mapcol">
    {#if forecast}
      <ForecastMap {forecast} lat={params.lat0} lon={params.lon0} {faultCorners} />
    {:else}
      <Map
        lat={params.lat0}
        lon={params.lon0}
        {faultCorners}
        interactive={false}
        zoom={5}
        class="h-60 lg:h-96"
      />
      <p class="t-body-sm muted caption">
        {faultCorners ? "Epicentro y plano de falla (rectángulo naranja)." : "Epicentro."}
      </p>
    {/if}
  </div>
</div>

<style>
  .layout {
    display: grid;
  }

  .main {
    min-width: 0;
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

  .coords {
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

  .trace {
    white-space: pre-wrap;
    overflow-wrap: anywhere;
  }

  .progress-head {
    display: flex;
    align-items: baseline;
    justify-content: space-between;
    gap: 12px;
  }

  .track {
    height: 6px;
    margin-top: 16px;
    overflow: hidden;
    border-radius: 3px;
    background: var(--ink-alpha-7);
  }

  .fill {
    height: 100%;
    border-radius: 3px;
    background: var(--tide-100);
    transition: width var(--duration-spring-snap) var(--ease-spring-snap);
  }

  .indeterminate {
    width: 100%;
    background: linear-gradient(90deg, var(--tide-24) 40%, var(--tide-100) 50%, var(--tide-24) 60%);
    background-size: 200% 100%;
    animation: shimmer 1.6s linear infinite;
  }

  .progress-note {
    margin-top: 16px;
  }

  .warn {
    color: var(--warn);
  }

  .retry {
    min-height: 44px;
    color: var(--tide-ink);
    font-weight: 450;
  }

  .retry:hover {
    text-decoration: underline;
  }

  .files li + li {
    border-top: 1px solid var(--border-faint);
  }

  .file {
    display: flex;
    min-height: 56px;
    align-items: center;
    gap: 12px;
    padding: 12px 16px;
    transition: background-color 0.15s;
  }

  .file:hover {
    background: var(--ink-alpha-2);
  }

  .file :global(.download) {
    flex-shrink: 0;
    color: var(--ink-alpha-48);
    rotate: 90deg;
    transition:
      transform 0.2s,
      color 0.2s;
  }

  .file:hover :global(.download) {
    color: var(--ink);
    transform: translateX(2px);
  }

  .file .t-label-lg {
    flex: 1;
  }

  .kind {
    color: var(--ink-alpha-64);
  }

  .others {
    padding-inline: 16px;
    border-top: 1px solid var(--border-faint);
  }

  .other {
    display: flex;
    min-height: 44px;
    align-items: center;
    justify-content: space-between;
    gap: 16px;
    transition: color 0.2s;
  }

  .other:hover {
    color: var(--tide-ink);
  }

  .first {
    font-weight: 450;
  }

  .summary {
    display: flex;
    flex-direction: column;
    gap: 8px;
  }

  .warning {
    color: var(--ink-alpha-64);
  }

  .source {
    padding-inline: 16px;
    border-top: 1px solid var(--border-faint);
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
    .indeterminate {
      animation: none;
      background: var(--tide-24);
    }
  }

  @media (min-width: 640px) {
    .block,
    .file,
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
      order: 1;
      border-right: 1px solid var(--border-faint);
    }

    .mapcol {
      position: sticky;
      top: var(--header-offset);
      order: 2;
      align-self: start;
      padding: 24px;
      border-bottom: 0;
    }

    .block {
      padding-block: 40px;
    }
  }
</style>
