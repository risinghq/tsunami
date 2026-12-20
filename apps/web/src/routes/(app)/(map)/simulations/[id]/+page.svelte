<script lang="ts">
  import { invalidateAll } from "$app/navigation";
  import { onDestroy } from "svelte";

  import ArrivalTable from "#lib/components/ArrivalTable.svelte";
  import ForecastKey from "#lib/components/ForecastKey.svelte";
  import SourceDetails from "#lib/components/SourceDetails.svelte";
  import StationRecords from "#lib/components/StationRecords.svelte";
  import Alert from "#lib/components/ui/Alert.svelte";
  import ArrowIcon from "#lib/components/ui/ArrowIcon.svelte";
  import Button from "#lib/components/ui/Button.svelte";
  import Disclosure from "#lib/components/ui/Disclosure.svelte";
  import DotSpinner from "#lib/components/ui/DotSpinner.svelte";
  import Status from "#lib/components/ui/Status.svelte";
  import { formatDuration, portArrivals } from "#lib/arrivals.js";
  import type { Calculation, TravelTimes } from "#lib/schema/compute.js";
  import {
    type ForecastGrids,
    type FloodSummary,
    floodExtent,
    type ForecastRecords,
    framesHeader,
    gridExtent,
    isForecast,
    loadFrames,
    loadGrids,
    readFlood,
    readRecords,
  } from "#lib/forecast.js";
  import { formatPeak, type StationRecord } from "#lib/station-records.js";
  import {
    formatCoordinates,
    formatDate,
    formatHeight,
    formatInstant,
    formatMagnitude,
    formatWhen,
  } from "#lib/format.js";
  import type { Corner } from "#lib/forecast-grid.js";
  import { ForecastView } from "#lib/forecast-view.svelte.js";
  import { coastById, terrainText } from "#lib/coasts.js";
  import { followJob } from "#lib/job-progress.js";
  import { getMapStage } from "#lib/map-stage.svelte.js";
  import { isFinished, milestonesOf } from "#lib/simulation-status.js";
  import { mapPoints } from "#lib/stations.js";

  interface Job {
    status: string;
    details: string | null;
    step: string | null;
    stepIndex: number | null;
    totalSteps: number | null;
    stepFraction: number | null;
    calculation: Calculation | null;
    travelTimes: TravelTimes | null;
    error: string | null;
    outputs: string[];
  }

  let { data } = $props();

  const params = $derived(data.sim.params);

  function fromSnapshot(): Job {
    const sim = data.sim;
    return {
      status: sim.status,
      details: sim.details,
      step: sim.step,
      stepIndex: sim.stepIndex,
      totalSteps: sim.totalSteps,
      stepFraction: sim.stepFraction,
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
      floods: Boolean(params.flood),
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
    flood_grid: ["Grilla de inundación", "u16"],
    flood_grid_header: ["Cabecera de la grilla de inundación", "JSON"],
    flood_summary: ["Resumen de la inundación", "JSON"],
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
    if (isFinished(snapshot.status)) return;

    const stop = followJob(`/simulations/${data.sim.id}/status`, {
      onFrame: (frame) => {
        live = {
          status: frame.status,
          details: frame.details,
          step: frame.step,
          stepIndex: frame.step_index,
          totalSteps: frame.total_steps,
          stepFraction: frame.step_fraction,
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
  interface Read {
    records: ForecastRecords | null;
    flood: FloodSummary | null;
    error: string | null;
  }
  const read = $derived.by((): Read => {
    const documents = data.sim.documents;
    if (documents.station_records === undefined) return { records: null, flood: null, error: null };
    try {
      return { records: readRecords(documents), flood: readFlood(documents), error: null };
    } catch (error) {
      return { records: null, flood: null, error: (error as Error).message };
    }
  });
  const records = $derived(read.records);
  const flood = $derived(read.flood);
  const floodedArea = $derived(floodExtent(data.sim.documents, flood));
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

  const forecast = new ForecastView(() => ({ grids, frames, flooded: floodedArea !== null }));

  // The key's card is kept from the first frame of a finished run, so the view does not shift
  // when the grids arrive.
  onDestroy(
    getMapStage().show({
      get view() {
        return {
          lat: params.lat0,
          lon: params.lon0,
          faultCorners,
          grid: gridBase ? forecast.image : null,
          // The flood covers one bay, which is a dot on the ocean's map.
          extent: gridBase && forecast.layer === "flood" ? floodedArea : extent,
          points: mapPoints(params.points),
          interactive: false,
          zoom: 5,
          onpointer: (point: Corner | null) => (forecast.pointer = point),
        };
      },
      left: side,
      get right() {
        return gridBase ? key : null;
      },
      rightFirst: true,
    }),
  );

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

  // Two decimals under 10, so a flood of a few blocks does not read as none.
  const formatMeasure = (value: number) => value.toFixed(value < 10 ? 2 : 1);

  const showResults = $derived(live.status === "completed");
  const hasArrivals = $derived(!expectsForecast && arrivals.length > 0 && !!live.travelTimes);
</script>

<svelte:head>
  <title>Mw {formatMagnitude(params.Mw)} · Simulaciones · Tsunami</title>
</svelte:head>

{#snippet key()}
  <ForecastKey view={forecast} error={gridError} />
{/snippet}

{#snippet side()}
  <aside class="side" aria-labelledby="sim-title">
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

    {#if live.status === "failed"}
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
          {params.flood
            ? "Tarda más de una hora, casi todo en la inundación."
            : data.sim.model === "forecast"
              ? "Tarda unos minutos."
              : "Tarda unos 15 minutos."}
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
              <span class="t-h4 num">{formatPeak(peakStation)}</span>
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

    {#if flood}
      <section aria-labelledby="flood-title" class="part">
        <div>
          <h2 id="flood-title" class="t-label-lg">Inundación en {coastById(flood.coast)?.name ?? flood.coast}</h2>
          <p class="t-body-sm muted">
            Sobre el modelo de elevación
            <a href="/docs/modelos#elevacion" class="link">{terrainText(flood.terrain).name}</a>,
            en las primeras {formatDuration(flood.seconds / 60)} tras el sismo.
          </p>
        </div>
        {#if flood.area > 0}
          <div class="figures">
            <div class="figure">
              <span class="t-body-sm muted">Área inundada</span>
              <span class="t-h4 num">{formatMeasure(flood.area)} km²</span>
            </div>
            <div class="figure">
              <span class="t-body-sm muted">Profundidad máxima</span>
              <span class="t-h4 num">{formatHeight(flood.deepest)}</span>
            </div>
            <div class="figure">
              <span class="t-body-sm muted">Alcance desde la orilla</span>
              <span class="t-h4 num">{formatMeasure(flood.reach)} km</span>
            </div>
          </div>
        {:else}
          <p class="t-body-md">El mar no entra a tierra en esta costa.</p>
        {/if}
      </section>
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

    {#if !gridBase}
      <p class="t-body-sm muted caption">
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
    text-decoration: underline;
    text-underline-offset: 3px;
    text-decoration-color: var(--ink-alpha-48);
  }

  .link:hover {
    text-decoration-color: currentcolor;
  }

  .figures {
    display: flex;
    flex-wrap: wrap;
    gap: 12px;
  }

  .figure {
    display: flex;
    flex: 1 1 auto;
    flex-direction: column;
    gap: 2px;
    padding: 12px 14px;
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
</style>
