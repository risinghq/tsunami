<script lang="ts">
  import { onDestroy, type Snippet } from "svelte";

  import ArrivalTable from "#lib/components/ArrivalTable.svelte";
  import QuakeKey from "#lib/components/QuakeKey.svelte";
  import QuakeSource from "#lib/components/QuakeSource.svelte";
  import Alert from "#lib/components/ui/Alert.svelte";
  import Button from "#lib/components/ui/Button.svelte";
  import Disclosure from "#lib/components/ui/Disclosure.svelte";
  import type { Corner } from "#lib/forecast-grid.js";
  import { formatInstant } from "#lib/format.js";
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
  import type { TravelTimes } from "#lib/schema/compute.js";
  import { canSimulate, earthquakeFromQuake } from "#lib/schema/earthquake.js";
  import type { QuakeDetail } from "#lib/schema/quake.js";

  /**
   * `title` renders the event's heading, shared with the forecast tab. `estimate` holds the quick
   * first-wave arrivals of an earthquake under the sea that has no forecast.
   */
  let {
    quake,
    estimate,
    title,
  }: { quake: QuakeDetail; estimate: TravelTimes | null; title: Snippet } = $props();

  const base = $derived(`/files/quakes/${quake.number}`);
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

{#snippet key()}
  {#if layer}
    <QuakeKey view={shaking} {layers} bind:layer={() => layer, (next) => (chosen = next)} error={loadError} />
  {/if}
{/snippet}

{#snippet side()}
  <aside class="side" aria-labelledby="event-title">
    {@render title()}
    <p class="t-body-sm muted">
      Registro del IGP: {formatInstant(new Date(quake.origin))} UTC · {formatDepth(quake.depth)} de profundidad{regime
        ? ` · ${regime}`
        : ""}
    </p>

    <dl class="facts t-body-md">
      <div>
        <dt class="muted">Mayor intensidad</dt>
        <dd class="t-label-md num">{orDash(quake.largest_intensity, formatIntensity)}</dd>
      </div>
      <div>
        <dt class="muted">Mayor PGA</dt>
        <dd class="t-label-md num">{orDash(quake.largest_pga, formatAcceleration)}</dd>
      </div>
      <div>
        <dt class="muted">Estaciones con registro</dt>
        <dd class="t-label-md num">{quake.records} de {quake.stations}</dd>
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

    {#if estimate}
      <section aria-labelledby="estimate-title" class="part">
        <h2 id="estimate-title" class="t-label-lg">Llegada estimada de una ola</h2>
        <p class="t-body-sm muted">
          El epicentro está bajo el mar y no se simuló un tsunami para este sismo. Estos tiempos son una estimación
          rápida de cuánto tardaría la primera ola en llegar a cada puerto si el sismo formara un tsunami. No son
          una alerta.
        </p>
        <ArrivalTable travelTimes={estimate} origin={quake.origin} limit={5} />
      </section>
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
