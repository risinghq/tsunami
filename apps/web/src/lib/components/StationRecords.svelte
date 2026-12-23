<script lang="ts">
  import { formatDuration } from "#lib/arrivals.js";
  import { formatHeight, formatInstant } from "#lib/format.js";
  import {
    chartAmplitude,
    formatPeak,
    seriesPath,
    type StationRecord,
    type StationRecords,
  } from "#lib/station-records.js";
  import { stationLevel, type StationLevel, type TideBasis, type Tides } from "#lib/tides.js";

  let { records, tides = null }: { records: StationRecords; tides?: Tides | null } = $props();

  const WIDTH = 600;
  const HEIGHT = 160;

  // Stations the wave reaches first lead; those where it stays under 1 cm go last.
  const stations = $derived(
    [...records.stations].sort((a, b) => (a.arrival ?? Infinity) - (b.arrival ?? Infinity)),
  );
  let chosen = $state<string | null>(null);
  const station = $derived(stations.find((s) => s.name === chosen) ?? stations[0]);

  let basis = $state<TideBasis>("predicted");
  const tideByName = $derived(new Map(tides?.stations.map((t) => [t.name, t]) ?? []));
  function levelOf(record: StationRecord): StationLevel | null {
    const tide = tideByName.get(record.name);
    return tide ? stationLevel(tide, basis) : null;
  }
  const level = $derived(station ? levelOf(station) : null);

  const duration = $derived(records.time.at(-1) ?? 1);
  const sea = $derived(
    station && level ? station.series.map((v, i) => v + level.tide[i]) : (station?.series ?? []),
  );
  const amplitude = $derived(chartAmplitude([...sea, ...(level?.tide ?? [])]));
  const scale = $derived({ width: WIDTH, height: HEIGHT, duration, amplitude });
  const path = $derived(seriesPath(records.time, sea, scale));
  const tidePath = $derived(level ? seriesPath(records.time, level.tide, scale) : "");
  const hours = $derived(Array.from({ length: Math.floor(duration / 3600) }, (_, i) => i + 1));
</script>

{#if station}
  <figure class="chart">
    <figcaption class="head">
      <label class="t-body-sm">
        <span class="muted">Estación</span>
        <select bind:value={() => station.name, (name) => (chosen = name)} class="t-label-md">
          {#each stations as s (s.name)}<option value={s.name}>{s.name}</option>{/each}
        </select>
      </label>
      <span class="t-mono-xs muted">{level ? "Ola y marea" : "Ola"}, ±{formatHeight(amplitude)}</span>
    </figcaption>
    <svg viewBox="0 0 {WIDTH} {HEIGHT}" preserveAspectRatio="none" role="img" aria-label="Nivel del mar en {station.name}">
      <line x1="0" x2={WIDTH} y1={HEIGHT / 2} y2={HEIGHT / 2} class="axis" />
      {#each hours as h (h)}
        <line x1={(h * 3600 * WIDTH) / duration} x2={(h * 3600 * WIDTH) / duration} y1="0" y2={HEIGHT} class="tick" />
      {/each}
      {#if tidePath}<path d={tidePath} class="tide" vector-effect="non-scaling-stroke" />{/if}
      <path d={path} class="trace" vector-effect="non-scaling-stroke" />
    </svg>
    <div class="hours t-mono-xs muted">
      <span>0 h</span>
      <span>{formatDuration(duration / 60)}</span>
    </div>
  </figure>
{/if}

{#if tides}
  <p id="basis-label" class="t-body-sm muted basis-label">Marea que se suma a la ola</p>
  <div class="basis" role="radiogroup" aria-labelledby="basis-label">
    <label class="option t-label-md" class:on={basis === "predicted"}>
      <input type="radio" bind:group={basis} value="predicted" />
      Marea prevista
    </label>
    <label class="option t-label-md" class:on={basis === "mhw"}>
      <input type="radio" bind:group={basis} value="mhw" />
      Pleamar media
    </label>
  </div>
{/if}

<table class="t-body-md">
  <thead class="t-label-xs muted">
    <tr>
      <th scope="col">Estación</th>
      <th scope="col">Arribo</th>
      <th scope="col">Altura máxima</th>
      {#if tides}<th scope="col" class="at-arrival">Marea al arribo</th><th scope="col">Nivel máximo</th>{/if}
    </tr>
  </thead>
  <tbody>
    {#each stations as s (s.name)}
      {@const sLevel = levelOf(s)}
      <tr class:current={s.name === station?.name}>
        <th scope="row">{s.name}</th>
        <td class="num">{s.arrival === null ? "—" : formatDuration(s.arrival / 60)}</td>
        <td class="num">{formatPeak(s)}</td>
        {#if tides}
          <td class="num at-arrival">{sLevel?.arrival == null ? "—" : formatHeight(sLevel.arrival)}</td>
          <td class="num">{sLevel ? formatHeight(sLevel.highest) : "—"}</td>
        {/if}
      </tr>
    {/each}
  </tbody>
</table>
{#if tides}
  <p class="t-body-sm muted note">
    Alturas sobre el nivel medio del mar. {basis === "predicted"
      ? `Marea prevista para el sismo del ${formatInstant(new Date(tides.origin))} UTC.`
      : "Pleamar media de cada mareógrafo, para planificar sin la hora del sismo."}
  </p>
{/if}
{#if stations.some((s) => s.arrival === null)}
  <p class="t-body-sm muted note">El arribo es la hora en que la ola alcanza 1 cm. Con «—» no lo alcanza.</p>
{/if}
{#if stations.some((s) => s.range)}
  <p class="t-body-sm muted note">
    En sismos tan grandes, la altura cambia con el tamaño de la ruptura, que aún no se conoce. El rango sale de dos
    tamaños publicados para esta magnitud. El mapa, el mareograma y el nivel máximo usan la ruptura más pequeña, con más deslizamiento.
  </p>
{/if}
{#if records.skipped.length > 0}
  <p class="t-body-sm muted skipped">Sin celda de mar cercana: {records.skipped.join(", ")}.</p>
{/if}

<style>
  .muted {
    color: var(--ink-alpha-64);
  }

  .chart {
    margin-bottom: 24px;
  }

  .head {
    display: flex;
    align-items: baseline;
    justify-content: space-between;
    gap: 12px;
    margin-bottom: 8px;
  }

  select {
    min-height: 44px;
    margin-left: 4px;
    border-radius: 6px;
    background: var(--ink-alpha-4);
    padding-inline: 8px;
  }

  svg {
    display: block;
    width: 100%;
    height: 160px;
    border-radius: 8px;
    background: var(--ink-alpha-2);
  }

  .axis {
    stroke: var(--ink-alpha-48);
    stroke-width: 1;
    vector-effect: non-scaling-stroke;
  }

  .tick {
    stroke: var(--ink-alpha-7);
    stroke-width: 1;
    vector-effect: non-scaling-stroke;
  }

  .trace {
    fill: none;
    stroke: var(--tide-100);
    stroke-width: 1.5;
  }

  .tide {
    fill: none;
    stroke: var(--ink-alpha-48);
    stroke-dasharray: 4 3;
    stroke-width: 1;
  }

  .basis-label {
    margin-bottom: 6px;
  }

  .basis {
    display: grid;
    grid-template-columns: 1fr 1fr;
    margin-bottom: 12px;
    padding: 2px;
    border-radius: 8px;
    background: var(--ink-alpha-4);
  }

  .option {
    position: relative;
    display: flex;
    min-height: 44px;
    align-items: center;
    justify-content: center;
    border-radius: 6px;
    color: var(--ink-alpha-72);
    cursor: pointer;
  }

  .option.on {
    background: var(--surface);
    box-shadow: var(--segment-shadow);
    color: var(--ink);
  }

  .option:has(:focus-visible) {
    outline: 2px solid var(--tide-100);
    outline-offset: 1px;
  }

  .option input {
    position: absolute;
    opacity: 0;
    pointer-events: none;
  }

  .note {
    margin-top: 12px;
  }

  .hours {
    display: flex;
    justify-content: space-between;
    margin-top: 4px;
  }

  table {
    width: 100%;
    border-collapse: collapse;
  }

  th,
  td {
    padding: 8px 0;
    text-align: left;
  }

  thead th {
    font-weight: inherit;
  }

  tbody tr {
    border-top: 1px solid var(--border-faint);
  }

  tbody th {
    font-weight: 400;
  }

  .current th {
    color: var(--tide-ink);
  }

  .num {
    padding-left: 12px;
    font-variant-numeric: tabular-nums;
    text-align: right;
    white-space: nowrap;
  }

  /* A phone fits four columns; the tide at arrival is the one a reader can spare. */
  @media (width < 640px) {
    .at-arrival {
      display: none;
    }
  }

  thead th:not(:first-child) {
    padding-left: 12px;
    text-align: right;
  }

  .skipped {
    margin-top: 12px;
  }

  @media (min-width: 768px) {
    select,
    .option {
      min-height: 36px;
    }
  }
</style>
