<script lang="ts">
  import { formatDuration, portArrivals } from "#lib/arrivals.js";
  import type { TravelTimes } from "#lib/schema/compute.js";

  let {
    travelTimes,
    origin,
    limit,
  }: {
    travelTimes: TravelTimes;
    /** The earthquake's UTC instant, ISO 8601. */
    origin: string;
    /** Show only the soonest ports until the reader asks for the rest. */
    limit?: number;
  } = $props();

  const all = $derived(portArrivals(travelTimes, origin));
  let expanded = $state(false);
  const rows = $derived(limit && !expanded ? all.slice(0, limit) : all);
  const hidden = $derived(all.length - rows.length);
  // Bars share one scale across every port, so showing more never resizes them.
  const latest = $derived(Math.max(1, ...all.map((row) => row.minutes)));
</script>

<!-- Columns follow the space the table gets, so it fits a side panel as well as a page. -->
<div class="arrivals">
<table class="t-body-md">
  <caption class="sr-only">Llegada de la primera ola por puerto, de la más próxima a la más tardía</caption>
  <thead>
    <tr class="t-label-xs head">
      <th scope="col">Puerto</th>
      <td class="track" aria-hidden="true"></td>
      <th scope="col" class="end">Llega en</th>
      <th scope="col" class="end">Hora UTC</th>
      <th scope="col" class="end distance">Distancia</th>
    </tr>
  </thead>
  <tbody class="num">
    {#each rows as row, i (row.port)}
      <tr>
        <th scope="row" class="t-label-md">{row.port}</th>
        <td class="track" aria-hidden="true">
          <span class="fill" class:lead={i === 0} style:--share={row.minutes / latest} style:--order={i}></span>
        </td>
        <td class="end" class:first={i === 0}>{formatDuration(row.minutes)}</td>
        <td class="end muted">
          {row.clock}{#if row.daysLater > 0}<span class="t-label-xs next">+{row.daysLater} d</span>{/if}
        </td>
        <td class="end muted distance">
          {row.distanceKm === null ? "" : `${Math.round(row.distanceKm).toLocaleString("es-PE")} km`}
        </td>
      </tr>
    {/each}
  </tbody>
</table>
{#if limit && all.length > limit}
  <button type="button" class="more t-label-md" aria-expanded={expanded} onclick={() => (expanded = !expanded)}>
    {expanded ? "Mostrar menos" : `Ver ${hidden} puertos más`}
  </button>
{/if}
</div>

<style>
  /* Size containment drops the content width, so the wrapper must claim its parent's width. */
  .arrivals {
    width: 100%;
    container-type: inline-size;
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

  .head > * {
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
    white-space: nowrap;
  }

  tbody th {
    white-space: nowrap;
  }

  .first {
    font-weight: 600;
  }

  .track {
    width: 40%;
    padding-left: 16px;
  }

  .fill {
    display: block;
    height: 6px;
    border-radius: 3px;
    background: var(--tide-24);
    transform: scaleX(var(--share));
    transform-origin: left;
    transition: transform var(--duration-spring-pop) var(--ease-spring-pop) calc(var(--order) * 30ms);
  }

  .fill.lead {
    background: var(--tide-100);
  }

  @starting-style {
    .fill {
      transform: scaleX(0);
    }
  }

  .muted {
    color: var(--ink-alpha-64);
  }

  .next {
    margin-left: 4px;
  }

  .distance {
    display: none;
  }

  .more {
    display: flex;
    min-height: 44px;
    align-items: center;
    color: var(--ink-alpha-64);
    transition: color 0.2s;
  }

  .more:hover {
    color: var(--ink);
  }

  @container (min-width: 440px) {
    .distance {
      display: table-cell;
    }
  }

  /* A table as wide as a page has the room for taller rows. */
  @container (min-width: 800px) {
    tbody th,
    tbody td {
      padding-block: 14px;
    }

    .more {
      margin-top: 8px;
    }
  }

  @media (min-width: 768px) {
    .more {
      min-height: 36px;
    }
  }
</style>
