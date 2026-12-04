<script lang="ts">
  import { formatDuration } from "#lib/arrivals.js";
  import { formatHeight } from "#lib/format.js";
  import { chartAmplitude, seriesPath, type StationRecords } from "#lib/station-records.js";

  let { records }: { records: StationRecords } = $props();

  const WIDTH = 600;
  const HEIGHT = 160;

  // Stations the wave reaches first lead; those it never reaches go last.
  const stations = $derived(
    [...records.stations].sort((a, b) => (a.arrival ?? Infinity) - (b.arrival ?? Infinity)),
  );
  let chosen = $state<string | null>(null);
  const station = $derived(stations.find((s) => s.name === chosen) ?? stations[0]);

  const duration = $derived(records.time.at(-1) ?? 1);
  const amplitude = $derived(station ? chartAmplitude(station.series) : 1);
  const path = $derived(
    station ? seriesPath(records.time, station.series, { width: WIDTH, height: HEIGHT, duration, amplitude }) : "",
  );
  const hours = $derived(Array.from({ length: Math.floor(duration / 3600) }, (_, i) => i + 1));
</script>

{#if station}
  <figure class="chart">
    <figcaption class="head">
      <label class="t-body-sm">
        <span class="muted">Mareograma en</span>
        <select bind:value={() => station.name, (name) => (chosen = name)} class="t-label-md">
          {#each stations as s (s.name)}<option value={s.name}>{s.name}</option>{/each}
        </select>
      </label>
      <span class="t-mono-xs muted">±{formatHeight(amplitude)}</span>
    </figcaption>
    <svg viewBox="0 0 {WIDTH} {HEIGHT}" preserveAspectRatio="none" role="img" aria-label="Nivel del mar en {station.name}">
      <line x1="0" x2={WIDTH} y1={HEIGHT / 2} y2={HEIGHT / 2} class="axis" />
      {#each hours as h (h)}
        <line x1={(h * 3600 * WIDTH) / duration} x2={(h * 3600 * WIDTH) / duration} y1="0" y2={HEIGHT} class="tick" />
      {/each}
      <path d={path} class="trace" vector-effect="non-scaling-stroke" />
    </svg>
    <div class="hours t-mono-xs muted">
      <span>0 h</span>
      <span>{formatDuration(duration / 60)}</span>
    </div>
  </figure>
{/if}

<table class="t-body-md">
  <thead class="t-label-xs muted">
    <tr><th scope="col">Estación</th><th scope="col">Arribo</th><th scope="col">Altura máxima</th></tr>
  </thead>
  <tbody>
    {#each stations as s (s.name)}
      <tr class:current={s.name === station?.name}>
        <th scope="row">
          <button type="button" onclick={() => (chosen = s.name)}>{s.name}</button>
        </th>
        <td class="num">{s.arrival === null ? "No llega" : formatDuration(s.arrival / 60)}</td>
        <td class="num">{formatHeight(s.peak)}</td>
      </tr>
    {/each}
  </tbody>
</table>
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
    min-height: 36px;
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
    stroke: var(--heat-100);
    stroke-width: 1.5;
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

  tbody button {
    min-height: 28px;
    text-align: left;
  }

  tbody button:hover,
  .current button {
    color: var(--heat-ink);
  }

  .num {
    font-variant-numeric: tabular-nums;
    text-align: right;
  }

  thead th:not(:first-child) {
    text-align: right;
  }

  .skipped {
    margin-top: 12px;
  }
</style>
