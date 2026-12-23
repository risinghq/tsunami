<script lang="ts">
  import ArrowIcon from "./ui/ArrowIcon.svelte";
  import { formatCoordinates, formatMagnitude, formatWhenShort } from "#lib/format.js";

  let {
    quakes,
    forecast,
  }: {
    quakes: { number: number; magnitude: number; lat: number; lon: number; origin: string }[];
    forecast: { id: string | number; magnitude: number; place: string; origin: string } | undefined;
  } = $props();

  const items = $derived([
    ...quakes.map((quake) => ({
      id: quake.number,
      source: "Reporte del IGP",
      magnitude: quake.magnitude,
      place: formatCoordinates(quake.lat, quake.lon),
      origin: quake.origin,
    })),
    ...(forecast ? [{ ...forecast, source: "Pronóstico automático" }] : []),
  ]);
</script>

{#if items.length > 0}
  <section aria-labelledby="live-title">
    <h2 id="live-title" class="sr-only">Últimos sismos</h2>
    <ul class="strip" style:--items={items.length}>
      {#each items as item (item.id)}
        <li>
          <a href="/events/{item.id}" class="item">
            <span class="t-body-sm muted">{item.source}</span>
            <span class="t-label-md num">M {formatMagnitude(item.magnitude)}</span>
            <span class="t-body-sm muted num place">{item.place}</span>
            <time class="t-body-sm muted" datetime={item.origin}>{formatWhenShort(new Date(item.origin))}</time>
          </a>
        </li>
      {/each}
    </ul>
    <a href="/events" class="all t-label-md">Todos los sismos <ArrowIcon /></a>
  </section>
{/if}

<style>
  section {
    position: relative;
  }

  .strip {
    display: grid;
  }

  li + li {
    border-top: 1px solid var(--border-faint);
  }

  .item {
    display: grid;
    height: 100%;
    grid-template-columns: 1fr auto;
    gap: 4px 12px;
    align-content: start;
    padding: 14px 16px;
    transition: background-color 0.2s;
  }

  .item:hover {
    background: var(--tide-6);
  }

  .item > :nth-child(even) {
    text-align: right;
  }

  .place {
    overflow: hidden;
    text-overflow: ellipsis;
    white-space: nowrap;
  }

  .muted {
    color: var(--ink-alpha-64);
  }

  .num {
    font-variant-numeric: tabular-nums;
  }

  .all {
    display: flex;
    min-height: 48px;
    align-items: center;
    justify-content: center;
    gap: 6px;
    border-top: 1px solid var(--border-faint);
    color: var(--tide-ink);
  }

  .all :global(svg) {
    transition: transform 0.3s var(--ease-disclosure);
  }

  .all:hover :global(svg) {
    transform: translateX(3px);
  }

  @media (min-width: 996px) {
    .strip {
      grid-template-columns: repeat(var(--items), 1fr);
    }

    li + li {
      border-top: 0;
      border-left: 1px solid var(--border-faint);
    }

    .item {
      padding: 20px 24px;
    }

    /* The first cell starts where the page's text does. */
    li:first-child .item {
      padding-left: 56px;
    }
  }
</style>
