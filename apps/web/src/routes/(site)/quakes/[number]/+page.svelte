<script lang="ts">
  import Map from "#lib/components/Map.svelte";
  import PageHeader from "#lib/components/PageHeader.svelte";
  import QuakeMap from "#lib/components/QuakeMap.svelte";
  import QuakeSource from "#lib/components/QuakeSource.svelte";
  import SectionLabel from "#lib/components/SectionLabel.svelte";
  import Alert from "#lib/components/ui/Alert.svelte";
  import Button from "#lib/components/ui/Button.svelte";
  import Disclosure from "#lib/components/ui/Disclosure.svelte";
  import { formatCoordinates, formatInstant, formatMagnitude } from "#lib/format.js";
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

  // The stations come with the page, so the table renders with it; loadQuakeLayer reports a broken file.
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
  const sectionCount = $derived((layer ? 1 : 0) + (files.length > 0 ? 1 : 0));

  function km(metres: number): string {
    return `${Math.round(metres / 1000).toLocaleString("es-PE")} km`;
  }
</script>

<svelte:head>
  <title>M {formatMagnitude(quake.magnitude)} · Sismos · Tsunami</title>
</svelte:head>

<PageHeader titleClass="t-h2" back={{ href: "/quakes", label: "Sismos" }}>
  {#snippet title()}
    M {formatMagnitude(quake.magnitude)}
    <span class="muted coords">· {formatCoordinates(quake.lat, quake.lon)}</span>
  {/snippet}
  {#snippet description()}
    Sismo del {formatInstant(new Date(quake.origin))} UTC · {formatDepth(quake.depth)} de profundidad{regime
      ? ` · ${regime}`
      : ""}
  {/snippet}
  {#snippet actions()}
    {#if simulable}
      <Button href="/new?quake={quake.number}">Simular tsunami</Button>
    {/if}
  {/snippet}
</PageHeader>

<div class="layout">
  <div class="main">
    <dl class="facts block t-body-md">
      <div>
        <dt class="t-label-xs muted">Mayor intensidad</dt>
        <dd class="t-h4 num">
          {quake.largest_intensity === null || quake.largest_intensity === undefined
            ? "—"
            : formatIntensity(quake.largest_intensity)}
        </dd>
      </div>
      <div>
        <dt class="t-label-xs muted">Mayor PGA</dt>
        <dd class="t-h4 num">
          {quake.largest_pga === null || quake.largest_pga === undefined ? "—" : formatAcceleration(quake.largest_pga)}
        </dd>
      </div>
      <div>
        <dt class="t-label-xs muted">Registros</dt>
        <dd class="t-h4 num">{quake.records} de {quake.stations}</dd>
      </div>
    </dl>

    {#if quake.error}
      <div class="block">
        <Alert tone="error" title="No se pudo hacer el mapa">
          El IGP publicó el sismo, pero el mapa falló. Se intenta de nuevo si el IGP agrega estaciones en los
          tres días siguientes al sismo.
          <Disclosure summary="Detalle técnico" variant="inset">
            <pre class="t-mono-xs trace">{quake.error}</pre>
          </Disclosure>
        </Alert>
      </div>
    {/if}

    {#if loadError}
      <div class="block"><Alert tone="error">No se pudo leer el mapa: {loadError}</Alert></div>
    {/if}

    {#if layer}
      <SectionLabel index={1} total={sectionCount} title="Estaciones" id="stations-title" />
      <section aria-labelledby="stations-title" class="block">
        {#if stations.length > 0}
          <table class="t-body-md">
            <caption class="sr-only">
              {layer.label} por estación, de la más cercana a la más lejana
            </caption>
            <thead>
              <tr class="t-label-xs head">
                <th scope="col">Estación</th>
                <th scope="col" class="end distance">Distancia</th>
                <th scope="col" class="end">Registrado</th>
                <th scope="col" class="end">Modelo</th>
                {#if showIntensity}<th scope="col" class="end">Intensidad</th>{/if}
              </tr>
            </thead>
            <tbody class="num">
              {#each stations as station (station.station)}
                <tr>
                  <th scope="row" class="t-label-md">{station.station}</th>
                  <td class="end muted distance">{km(station.distance)}</td>
                  <td class="end">{formatAcceleration(station.observed)}</td>
                  <td class="end muted">{formatAcceleration(station.predicted)}</td>
                  {#if showIntensity}
                    <td class="end">{station.intensity === undefined ? "" : formatIntensity(station.intensity)}</td>
                  {/if}
                </tr>
              {/each}
            </tbody>
          </table>
          <p class="t-body-sm muted note">
            {layer.label} registrada en cada estación y la que predice el modelo de movimiento del suelo antes de
            ajustarse a los registros. Distancia al hipocentro.
          </p>
        {:else if !loadError}
          <p class="t-body-md muted">Ninguna estación registró este sismo.</p>
        {/if}
      </section>
    {/if}

    {#if files.length > 0}
      <SectionLabel index={sectionCount} total={sectionCount} title="Archivos" id="files-title" />
      <section aria-labelledby="files-title" class="others">
        <Disclosure summary="Grillas, estaciones y mapa ({files.length})" variant="inset">
          <ul>
            {#each files as name (name)}
              <li>
                <a href="{base}/{name}" class="other t-mono-xs" download>{name}</a>
              </li>
            {/each}
          </ul>
        </Disclosure>
      </section>
    {/if}
    <div class="others"><QuakeSource /></div>
  </div>

  <div class="mapcol">
    {#if layer}
      <QuakeMap {layers} bind:layer={() => layer, (next) => (chosen = next)} data={loaded} lat={quake.lat} lon={quake.lon} />
    {:else}
      <Map lat={quake.lat} lon={quake.lon} interactive={false} zoom={6} class="h-60 lg:h-96" />
      <p class="t-body-sm muted caption">Epicentro.</p>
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

  .coords {
    font-weight: 400;
  }

  .block {
    padding: 32px 16px;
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

  table {
    width: 100%;
    border-collapse: collapse;
  }

  th,
  td {
    padding: 10px 0;
    text-align: left;
  }

  .head {
    color: var(--ink-alpha-64);
  }

  .head th {
    padding-block: 8px;
    border-bottom: 1px solid var(--border-faint);
    font-weight: 450;
  }

  tbody tr + tr {
    border-top: 1px solid var(--border-faint);
  }

  .end {
    padding-left: 16px;
    text-align: right;
  }

  .distance {
    display: none;
  }

  .note {
    margin-top: 16px;
  }

  .others {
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
    .others {
      padding-inline: 32px;
    }

    .distance {
      display: table-cell;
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
