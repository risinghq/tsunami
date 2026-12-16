<script lang="ts">
  import { onDestroy } from "svelte";

  import QuakeKey from "#lib/components/QuakeKey.svelte";
  import QuakeSource from "#lib/components/QuakeSource.svelte";
  import Alert from "#lib/components/ui/Alert.svelte";
  import ArrowIcon from "#lib/components/ui/ArrowIcon.svelte";
  import Button from "#lib/components/ui/Button.svelte";
  import Disclosure from "#lib/components/ui/Disclosure.svelte";
  import type { Corner } from "#lib/forecast-grid.js";
  import { formatCoordinates, formatInstant, formatMagnitude } from "#lib/format.js";
  import { getMapStage } from "#lib/map-stage.svelte.js";
  import { QuakeView } from "#lib/quake-view.svelte.js";
  import {
    formatAcceleration,
    formatDepth,
    formatIntensity,
    layersOf,
    loadQuakeLayer,
    parseQuakeStations,
    type QuakeLayer,
    type QuakeLayerData,
    regimeLabel,
  } from "#lib/quakes.js";
  import { canSimulate, earthquakeFromQuake } from "#lib/schema/earthquake.js";

  let { data } = $props();

  const quake = $derived(data.quake);
  const base = $derived(`/quakes/${quake.number}/files`);
  const layers = $derived(layersOf(quake.files));
  const regime = $derived(regimeLabel(quake.regime));
  const simulable = $derived(canSimulate(earthquakeFromQuake(quake)));

  let chosen = $state<QuakeLayer | null>(null);
  const layer = $derived(layers.find((l) => l.grid === chosen?.grid) ?? layers[0] ?? null);

  let loaded = $state<QuakeLayerData | null>(null);
  let loadError = $state<string | null>(null);

  $effect(() => {
    loaded = null;
    loadError = null;
    if (!layer) return;
    let current = true;
    loadQuakeLayer(fetch, base, layer, quake.documents).then(
      (result) => current && (loaded = result),
      (error: Error) => current && (loadError = error.message),
    );
    return () => (current = false);
  });

  // The stations come with the page, so the table and the map's points render with it;
  // loadQuakeLayer reports a broken file.
  const stations = $derived.by(() => {
    if (!layer) return [];
    try {
      return parseQuakeStations(quake.documents[`${layer.stations}.geojson`]);
    } catch {
      return [];
    }
  });
  const showIntensity = $derived(stations.some((s) => s.intensity !== undefined));
  const files = $derived([...quake.files].sort());

  const shaking = new QuakeView(() => ({ layer, data: loaded, stations }));

  onDestroy(
    getMapStage().show({
      get view() {
        return {
          lat: quake.lat,
          lon: quake.lon,
          faultCorners: null,
          grid: shaking.image,
          points: shaking.points,
          interactive: false,
          zoom: 6,
          onpointer: (point: Corner | null) => (shaking.pointer = point),
        };
      },
      left: side,
      get right() {
        return layer ? key : null;
      },
      rightFirst: true,
    }),
  );

  function km(metres: number): string {
    return `${Math.round(metres / 1000).toLocaleString("es-PE")} km`;
  }

  function orDash(value: number | null | undefined, format: (value: number) => string): string {
    return value === null || value === undefined ? "—" : format(value);
  }
</script>

<svelte:head>
  <title>M {formatMagnitude(quake.magnitude)} · Sismos · Tsunami</title>
</svelte:head>

{#snippet key()}
  {#if layer}
    <QuakeKey view={shaking} {layers} bind:layer={() => layer, (next) => (chosen = next)} error={loadError} />
  {/if}
{/snippet}

{#snippet side()}
  <aside class="side" aria-labelledby="quake-title">
    <header class="head">
      <a href="/quakes" class="back t-body-sm"><ArrowIcon class="back-arrow" /> Sismos</a>
      <h1 id="quake-title" class="t-h4">
        M {formatMagnitude(quake.magnitude)}
        <span class="sr-only">en</span>
        <span class="coords t-body-md muted">{formatCoordinates(quake.lat, quake.lon)}</span>
      </h1>
      <p class="t-body-sm muted">
        {formatInstant(new Date(quake.origin))} UTC · {formatDepth(quake.depth)} de profundidad{regime
          ? ` · ${regime}`
          : ""}
      </p>
    </header>

    <dl class="figures">
      <div class="figure">
        <dt class="t-body-sm muted">Mayor intensidad</dt>
        <dd class="t-h4 num">{orDash(quake.largest_intensity, formatIntensity)}</dd>
      </div>
      <div class="figure">
        <dt class="t-body-sm muted">Mayor PGA</dt>
        <dd class="t-h4 num">{orDash(quake.largest_pga, formatAcceleration)}</dd>
      </div>
      <div class="figure">
        <dt class="t-body-sm muted">Registros</dt>
        <dd class="t-h4 num">{quake.records} de {quake.stations}</dd>
      </div>
    </dl>

    {#if simulable}
      <div><Button href="/new?quake={quake.number}">Simular tsunami</Button></div>
    {/if}

    {#if quake.error}
      <Alert tone="error" title="No se pudo hacer el mapa">
        El IGP publicó el sismo, pero el mapa falló. Se intenta de nuevo si el IGP agrega estaciones en los tres
        días siguientes al sismo.
        <Disclosure summary="Detalle técnico" variant="inset">
          <pre class="t-mono-xs trace">{quake.error}</pre>
        </Disclosure>
      </Alert>
    {/if}

    {#if layer}
      <section aria-labelledby="stations-title" class="part">
        <h2 id="stations-title" class="t-label-lg">Estaciones</h2>
        {#if stations.length > 0}
          <table class="t-body-sm">
            <caption class="sr-only">{layer.label} por estación, de la más cercana a la más lejana</caption>
            <thead>
              <tr class="t-label-xs cols">
                <th scope="col">Estación</th>
                <th scope="col" class="end">Registrado</th>
                <th scope="col" class="end">Modelo</th>
                {#if showIntensity}<th scope="col" class="end">Intensidad</th>{/if}
              </tr>
            </thead>
            <tbody class="num">
              {#each stations as station (station.station)}
                <tr>
                  <th scope="row">
                    <span class="t-label-md">{station.station}</span>
                    <span class="distance muted">{km(station.distance)}</span>
                  </th>
                  <td class="end">{formatAcceleration(station.observed)}</td>
                  <td class="end muted">{formatAcceleration(station.predicted)}</td>
                  {#if showIntensity}
                    <td class="end">{station.intensity === undefined ? "" : formatIntensity(station.intensity)}</td>
                  {/if}
                </tr>
              {/each}
            </tbody>
          </table>
          <p class="t-body-sm muted">
            {layer.label} registrada en cada estación y la que predice el modelo de movimiento del suelo antes de
            ajustarse a los registros. Distancia al hipocentro.
          </p>
        {:else if !loadError}
          <p class="t-body-md muted">Ninguna estación registró este sismo.</p>
        {/if}
      </section>
    {/if}

    {#if files.length > 0}
      <section aria-labelledby="files-title" class="part">
        <h2 id="files-title" class="t-label-lg">Archivos</h2>
        <Disclosure summary="Grillas, estaciones y mapa ({files.length})" variant="inset">
          <ul>
            {#each files as name (name)}
              <li><a href="{base}/{name}" class="other t-mono-xs" download>{name}</a></li>
            {/each}
          </ul>
        </Disclosure>
      </section>
    {/if}

    <div class="part"><QuakeSource /></div>

    {#if !layer}
      <p class="t-body-sm muted">En el mapa: epicentro.</p>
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

  .figures {
    display: grid;
    grid-template-columns: repeat(3, minmax(0, 1fr));
    gap: 8px;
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

  table {
    width: 100%;
    border-collapse: collapse;
  }

  th,
  td {
    padding: 8px 0;
    text-align: left;
    vertical-align: top;
  }

  .cols {
    color: var(--ink-alpha-64);
  }

  .cols th {
    padding-block: 6px;
    border-bottom: 1px solid var(--border-faint);
    font-weight: 450;
  }

  tbody tr + tr {
    border-top: 1px solid var(--border-faint);
  }

  .distance {
    display: block;
    font-weight: 400;
  }

  .end {
    padding-left: 12px;
    text-align: right;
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
