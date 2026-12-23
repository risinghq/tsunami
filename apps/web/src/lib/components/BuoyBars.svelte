<script lang="ts">
  import { onMount } from "svelte";

  import { watchVisible } from "#lib/visible.js";

  interface Row {
    event: string;
    buoy: string;
    /** Highest wave the buoy recorded, cm. */
    record: number;
    /** Highest wave the simulation gave at the buoy, cm. */
    model: number;
    /** Correlation of the two series. */
    r: number;
  }

  let { rows }: { rows: Row[] } = $props();

  const top = $derived(Math.max(...rows.flatMap((row) => [row.record, row.model])));

  // The bars grow once, the first time the reader reaches them.
  let seen = $state(false);
  let node: HTMLTableElement;
  onMount(() => {
    const stop = watchVisible(
      node,
      (visible) => {
        if (!visible) return;
        seen = true;
        stop();
      },
      0.3,
    );
    return stop;
  });
</script>

<table bind:this={node} class="t-body-md" class:seen>
  <caption class="sr-only">Altura máxima medida por la boya y simulada, en centímetros, y correlación</caption>
  <thead>
    <tr class="t-mono-xs head">
      <th scope="col">Sismo · boya</th>
      <th scope="col">
        <span class="key"><span class="swatch record"></span>Medido</span>
        <span class="key"><span class="swatch model"></span>Simulado</span>
      </th>
      <th scope="col" class="end">r</th>
    </tr>
  </thead>
  <tbody class="num">
    {#each rows as row, i (`${row.event}-${row.buoy}`)}
      <tr style:--order={i}>
        <th scope="row">
          <span class="t-label-md">{row.event}</span>
          <span class="t-mono-xs muted buoy">{row.buoy}</span>
        </th>
        <td>
          <div class="pair">
          <span class="bar">
            <span class="fill record" style:--share={row.record / top}></span>
            <span class="t-mono-xs value">{row.record} cm</span>
          </span>
          <span class="bar">
            <span class="fill model" style:--share={row.model / top}></span>
            <span class="t-mono-xs value">{row.model} cm</span>
          </span>
          </div>
        </td>
        <td class="end">{row.r.toFixed(2)}</td>
      </tr>
    {/each}
  </tbody>
</table>

<style>
  table {
    width: 100%;
    border-collapse: collapse;
  }

  th,
  td {
    padding: 14px 16px 14px 0;
    border-bottom: 1px solid var(--border-faint);
    text-align: left;
    vertical-align: middle;
  }

  .head th {
    color: var(--ink-alpha-64);
    font-weight: inherit;
    text-transform: uppercase;
  }

  th:last-child,
  td:last-child {
    padding-right: 0;
  }

  th[scope="row"] {
    width: 1%;
    white-space: nowrap;
  }

  .buoy {
    display: block;
    margin-top: 2px;
  }

  .muted {
    color: var(--ink-alpha-64);
  }

  .key {
    display: inline-flex;
    align-items: center;
    gap: 6px;
    margin-right: 16px;
  }

  .swatch {
    width: 10px;
    height: 4px;
    border-radius: 2px;
  }

  .pair {
    display: flex;
    flex-direction: column;
    gap: 6px;
  }

  .bar {
    display: flex;
    align-items: center;
    gap: 8px;
  }

  .fill {
    display: block;
    /* The longest bar leaves room for its value. */
    width: calc(var(--share) * (100% - 56px));
    min-width: 2px;
    flex: none;
    height: 6px;
    border-radius: 3px;
    transform: scaleX(0);
    transform-origin: left;
    transition: transform var(--duration-spring-pop) var(--ease-spring-pop) calc(var(--order) * 60ms);
  }

  .record {
    background: var(--ink-alpha-48);
  }

  .model {
    background: var(--tide-100);
  }

  .seen .fill {
    transform: scaleX(1);
  }

  .value {
    color: var(--ink-alpha-64);
    white-space: nowrap;
  }

  .end {
    width: 1%;
    text-align: right;
  }

  @media (prefers-reduced-motion: reduce) {
    .fill {
      transform: none;
    }
  }

  @media (scripting: none) {
    .fill {
      transform: none;
    }
  }
</style>
