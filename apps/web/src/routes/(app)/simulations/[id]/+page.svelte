<script lang="ts">
  import { enhance } from "$app/forms";
  import { invalidateAll } from "$app/navigation";
  import type { Calculation, TravelTimes } from "@tsdhn/api-client";
  import { MediaQuery } from "svelte/reactivity";

  import ArrivalTable from "#lib/components/ArrivalTable.svelte";
  import ForecastMap from "#lib/components/ForecastMap.svelte";
  import Map from "#lib/components/Map.svelte";
  import SourceDetails from "#lib/components/SourceDetails.svelte";
  import StationRecords from "#lib/components/StationRecords.svelte";
  import Alert from "#lib/components/ui/Alert.svelte";
  import ArrowIcon from "#lib/components/ui/ArrowIcon.svelte";
  import Button from "#lib/components/ui/Button.svelte";
  import Disclosure from "#lib/components/ui/Disclosure.svelte";
  import DotSpinner from "#lib/components/ui/DotSpinner.svelte";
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
  import { canResubmit, isFinished, milestonesOf } from "#lib/simulation-status.js";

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
  const milestones = $derived(
    milestonesOf({
      status: live.status,
      step: live.step,
      hasSource: live.calculation !== null,
      hasArrivals: live.travelTimes !== null,
    }),
  );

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
    surface_frames: ["Evolución de la superficie del mar", "i8"],
    surface_frames_header: ["Cabecera de la evolución", "JSON"],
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

  // The job row carries the records, so they render with the page. Only the grids, megabytes that
  // colour the map, are fetched; their files expire with retention while the records stay.
  const read = $derived.by((): { records: ForecastRecords | null; error: string | null } => {
    if (data.sim.documents.station_records === undefined) return { records: null, error: null };
    try {
      return { records: readRecords(data.sim.documents), error: null };
    } catch (error) {
      return { records: null, error: (error as Error).message };
    }
  });
  const records = $derived(read.records);
  let grids = $state<ForecastGrids | null>(null);
  let gridError = $state<string | null>(null);
  const forecastError = $derived(read.error ?? gridError);
  const extent = $derived(gridExtent(data.sim.documents));

  // Primitives, so a new `live` object with the same outputs does not fetch again.
  const gridBase = $derived(
    live.status === "completed" && !data.sim.outputsExpiredAt && isForecast(live.outputs)
      ? `/simulations/${data.sim.id}/outputs`
      : null,
  );

  // The cards float over the map only on a wide screen; there the map keeps its data clear of them.
  // The layer card's room is kept from the first frame, so the view does not shift when it fills.
  const wide = new MediaQuery("min-width: 996px");
  const padding = $derived(
    wide.current
      ? { top: 16, right: records && gridBase ? 352 : 16, bottom: 16, left: 452 }
      : { top: 0, right: 0, bottom: 0, left: 0 },
  );

  $effect(() => {
    grids = null;
    gridError = null;
    if (!gridBase) return;
    let current = true;
    loadGrids(fetch, gridBase, data.sim.documents).then(
      (loaded) => current && (grids = loaded),
      (error: Error) => current && (gridError = error.message),
    );
    return () => (current = false);
  });

  // A run from before the timelapse kept no frames, and the layer stays hidden.
  const frames = $derived.by(() => {
    const header = framesHeader(data.sim.documents);
    const base = gridBase;
    if (!header || !base || !live.outputs.includes("surface_frames")) return null;
    return { header, load: () => loadFrames(fetch, base, header) };
  });

  const eventLabel = $derived(`Sismo del ${formatInstant(new Date(params.origin))} UTC`);

  // A forecast's station records and the travel-time table both give arrivals, from different
  // methods. Show one source: the forecast's records when it ran, the travel times otherwise. A
  // DHN run draws the same map grids but keeps no station records.
  const expectsForecast = $derived(gridBase !== null && data.sim.model === "forecast");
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

  const showResults = $derived(live.status === "completed");
  const hasArrivals = $derived(!expectsForecast && arrivals.length > 0 && !!live.travelTimes);
</script>

<svelte:head>
  <title>Mw {formatMagnitude(params.Mw)} · Simulaciones · Tsunami</title>
</svelte:head>

<div class="stage">
  {#if records && gridBase}
    <ForecastMap
      {records}
      {grids}
      {frames}
      {extent}
      error={gridError}
      lat={params.lat0}
      lon={params.lon0}
      {faultCorners}
      {padding}
      bleed
      cooperative={!wide.current}
      mapClass="map"
      controlsClass="panel map-key"
    />
  {:else}
    <Map
      lat={params.lat0}
      lon={params.lon0}
      {faultCorners}
      interactive={false}
      zoom={5}
      {padding}
      bleed
      cooperative={!wide.current}
      class="map"
    />
  {/if}

  <aside class="panel side" aria-labelledby="sim-title">
    <header class="head">
      <a href="/simulations" class="back t-body-sm"><ArrowIcon class="back-arrow" /> Simulaciones</a>
      <div class="title-row">
        <h1 id="sim-title" class="t-h4">
          Mw {formatMagnitude(params.Mw)}
          <span class="sr-only">en</span>
          <span class="coords t-body-md muted">{formatCoordinates(params.lat0, params.lon0)}</span>
        </h1>
        <Status status={live.status} />
      </div>
      <p class="t-body-sm muted">
        {eventLabel} · creada
        <time datetime={data.sim.createdAt.toISOString()}>{formatWhen(data.sim.createdAt)}</time>
      </p>
    </header>

    {#if canResubmit(live.status)}
      <div class="stack">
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
      <div class="stack">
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
      <section aria-labelledby="progress-title" class="stack">
        <h2 id="progress-title" class="t-label-lg">Avance</h2>
        <ol class="milestones" aria-live="polite">
          {#each milestones as step (step.label)}
            <li class="milestone {step.state}" aria-current={step.state === "current" ? "step" : undefined}>
              <span class="mark" aria-hidden="true">
                {#if step.state === "current"}<DotSpinner />{:else if step.state === "done"}✓{/if}
              </span>
              <span class="t-body-md">{step.label}</span>
            </li>
          {/each}
        </ol>
        <p class="t-body-sm muted">
          {data.sim.model === "forecast" ? "Tarda unos minutos." : "Tarda unos 15 minutos."}
          Puede cerrar esta página: la simulación sigue y la encontrará en
          <a href="/simulations" class="link">Simulaciones</a>.
        </p>
        {#if reconnecting}<p class="t-body-sm warn">Reconectando…</p>{/if}
        {#if lostStream}
          <p class="t-body-sm warn">
            Se perdió la conexión con el avance.
            <button type="button" class="retry" onclick={() => invalidateAll()}>Reintentar</button>
          </p>
        {/if}
      </section>
    {:else if showResults}
      <section aria-label="Resumen" class="figures">
        {#if expectsForecast}
          {#if firstStation}
            <div class="figure">
              <span class="t-body-sm muted">Primera ola</span>
              <span class="t-h4 num">{formatDuration((firstStation.arrival ?? 0) / 60)}</span>
              <span class="t-body-sm">{firstStation.name}</span>
            </div>
          {:else if records}
            <p class="t-body-md">La ola no llega a ninguna estación.</p>
          {/if}
          {#if peakStation}
            <div class="figure">
              <span class="t-body-sm muted">Altura máxima</span>
              <span class="t-h4 num">{formatHeight(peakStation.peak)}</span>
              <span class="t-body-sm">{peakStation.name}</span>
            </div>
          {/if}
        {:else if arrivals.length > 0}
          <div class="figure">
            <span class="t-body-sm muted">Primera ola</span>
            <span class="t-h4 num">{formatDuration(arrivals[0].minutes)}</span>
            <span class="t-body-sm">{arrivals[0].port} · {arrivals[0].clock} UTC</span>
          </div>
        {/if}
      </section>
      {#if live.calculation}
        <p class="t-body-sm muted warning">{live.calculation.tsunami_warning}</p>
      {/if}
      {#if forecastError}
        <Alert tone="error">No se pudieron leer los mapas: {forecastError}</Alert>
      {/if}
      <div><Button href="/new?from={data.sim.id}" variant="secondary">Repetir con otros datos</Button></div>
    {/if}

    {#if records}
      <section aria-labelledby="stations-title" class="part">
        <h2 id="stations-title" class="t-label-lg">Mareogramas</h2>
        <StationRecords records={records.stations} tides={records.tides} />
      </section>
    {/if}

    {#if hasArrivals && live.travelTimes}
      <section aria-labelledby="arrivals-title" class="part">
        <h2 id="arrivals-title" class="t-label-lg">Llegada de la primera ola</h2>
        <ArrivalTable travelTimes={live.travelTimes} origin={params.origin} />
      </section>
    {/if}

    {#if showResults}
      <section aria-labelledby="files-title" class="part">
        <h2 id="files-title" class="t-label-lg">Archivos</h2>
        {#if data.sim.outputsExpiredAt}
          <p class="t-body-md muted">
            Los archivos de esta simulación se eliminaron el
            {formatDate(data.sim.outputsExpiredAt)}. Los parámetros y los tiempos de
            arribo se conservan.
          </p>
        {:else if mainFiles.length === 0 && otherFiles.length === 0}
          <p class="t-body-md muted">La simulación terminó, pero no dejó archivos.</p>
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
      <div class="part"><SourceDetails calculation={live.calculation} variant="inset" /></div>
    {/if}

    {#if !(records && gridBase)}
      <p class="t-body-sm muted caption">
        {faultCorners ? "En el mapa: epicentro y plano de falla (rectángulo azul punteado)." : "En el mapa: epicentro."}
      </p>
    {/if}
  </aside>
</div>

<style>
  .stage {
    display: flex;
    flex-direction: column;
  }

  .stage :global(.map) {
    height: 42dvh;
    flex: none;
  }

  .panel {
    padding: 24px 16px;
    border-bottom: 1px solid var(--border-faint);
    background: var(--surface);
  }

  /* ForecastMap's legend and layer switch; a class passed to a child is not scoped here. */
  .stage :global(.map-key) {
    margin: 0;
    padding: 20px 16px;
    border-bottom: 1px solid var(--border-faint);
    background: var(--surface);
  }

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

  .milestones {
    display: flex;
    flex-direction: column;
    gap: 10px;
  }

  .milestone {
    display: flex;
    align-items: center;
    gap: 12px;
    color: var(--ink-alpha-48);
    transition: color 0.3s;
  }

  .milestone.done,
  .milestone.current {
    color: var(--ink);
  }

  .mark {
    display: grid;
    width: 20px;
    height: 20px;
    flex: none;
    place-items: center;
    border: 1px solid var(--border-faint);
    border-radius: 50%;
    color: var(--tide-ink);
    font-size: 11px;
  }

  .done .mark {
    border-color: var(--tide-100);
    background: color-mix(in srgb, var(--tide-100) 10%, transparent);
  }

  .current .mark {
    border-color: transparent;
  }

  .link {
    color: var(--tide-ink);
  }

  .link:hover {
    text-decoration: underline;
  }

  .figures {
    display: grid;
    grid-template-columns: repeat(auto-fit, minmax(9rem, 1fr));
    gap: 12px;
  }

  .figure {
    display: flex;
    flex-direction: column;
    gap: 2px;
    padding: 12px 14px;
    border: 1px solid var(--border-faint);
    border-radius: 8px;
  }

  .num {
    font-variant-numeric: tabular-nums;
  }

  .trace {
    white-space: pre-wrap;
    overflow-wrap: anywhere;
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

  .files {
    border: 1px solid var(--border-faint);
    border-radius: 8px;
  }

  .file {
    display: flex;
    min-height: 52px;
    align-items: center;
    gap: 12px;
    padding: 10px 14px;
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

  @media (min-width: 640px) {
    .panel {
      padding-inline: 32px;
    }
  }

  /* The map fills the stage and the cards float over it. */
  @media (min-width: 996px) {
    .stage {
      position: relative;
      height: 100%;
    }

    .stage :global(.map) {
      position: absolute;
      inset: 0;
      height: auto;
    }

    .panel,
    .stage :global(.map-key) {
      position: absolute;
      z-index: 2;
      overflow-y: auto;
      overscroll-behavior: contain;
      padding: 24px;
      border: 0;
      border-radius: 12px;
      background: var(--surface);
      box-shadow: var(--float-shadow);
    }

    .side {
      top: 16px;
      bottom: 16px;
      left: 16px;
      width: 420px;
    }

    /* Below the map's zoom buttons, which sit in the top right corner. */
    .stage :global(.map-key) {
      right: 16px;
      bottom: 16px;
      width: 320px;
      max-height: calc(100% - 152px);
      padding: 20px;
    }
  }
</style>
