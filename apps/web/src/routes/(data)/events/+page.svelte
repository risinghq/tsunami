<script lang="ts">
  import { invalidateAll } from "$app/navigation";

  import PageHeader from "#lib/components/PageHeader.svelte";
  import QuakeSource from "#lib/components/QuakeSource.svelte";
  import ArrowIcon from "#lib/components/ui/ArrowIcon.svelte";
  import { formatCoordinates, formatMagnitude, formatWhen } from "#lib/format.js";
  import {
    formatAcceleration,
    formatDepth,
    formatIntensity,
    formatPeruClock,
    groupByDay,
  } from "#lib/quakes.js";
  import { canSimulate, earthquakeFromQuake } from "#lib/schema/earthquake.js";

  let { data } = $props();

  const FORECAST_BADGE: Record<string, string> = {
    queued: "Pronóstico en cola",
    running: "Pronóstico en curso",
    completed: "Pronóstico listo",
    failed: "Pronóstico fallido",
  };

  // IGP maps and USGS forecasts arrive minutes after the earthquake, so the list
  // refreshes itself for a reader who leaves it open.
  $effect(() => {
    const timer = setInterval(() => void invalidateAll(), 60_000);
    return () => clearInterval(timer);
  });
</script>

<svelte:head>
  <title>Sismos · Tsunami</title>
  <link rel="alternate" type="application/atom+xml" title="Sismos · Tsunami" href="/events/feed.xml" />
</svelte:head>

<PageHeader compact>
  {#snippet title()}Sismos{/snippet}
  {#snippet description()}
    Sismos registrados por el IGP, con su mapa de sacudimiento, y sismos grandes en el mar, con pronóstico de
    tsunami. En hora de Perú.
    <a href="/events/feed.xml" class="feed" type="application/atom+xml">Suscribirse al feed</a>
  {/snippet}
</PageHeader>

<div class="page-content">
  {#if data.quakes.length === 0}
    <p class="t-body-md muted gutter empty">
      Aún no hay sismos. La lista se actualiza sola cuando el IGP publica uno.
    </p>
  {:else}
    {#each groupByDay(data.quakes) as group (group.day)}
      <section aria-labelledby="day-{group.day}">
        <h2 id="day-{group.day}" class="t-label-md gutter day">{group.label}</h2>
        <ul>
          {#each group.quakes as event (event.id)}
            {@const origin = new Date(event.origin)}
            {@const { quake, forecast } = event}
            <li>
              <a href="/events/{event.id}" class="row gutter">
                <div class="main">
                  <p class="t-label-lg num title">
                    M {formatMagnitude(event.magnitude)}
                    <span class="muted coords">
                      · {quake ? formatCoordinates(event.lat, event.lon) : forecast?.place}
                    </span>
                    {#if forecast}
                      <span class="t-label-xs in-range">{FORECAST_BADGE[forecast.status] ?? "Pronóstico"}</span>
                    {:else if quake && canSimulate(earthquakeFromQuake(quake))}
                      <span class="t-label-xs in-range quiet">Se puede simular</span>
                    {/if}
                  </p>
                  <p class="t-body-sm muted detail num">
                    {#if quake}
                      {formatDepth(quake.depth)} de profundidad
                      <span class="extra">
                        · {quake.stations} {quake.stations === 1 ? "estación" : "estaciones"}
                      </span>
                      {#if quake.error}
                        · <span class="warn">Sin mapa</span>
                      {:else if quake.largest_pga !== null && quake.largest_pga !== undefined}
                        <span class="extra">· PGA {formatAcceleration(quake.largest_pga)}</span>
                      {/if}
                    {:else if forecast}
                      {formatDepth(forecast.depth * 1000)} de profundidad
                      <span class="extra">· sin registro del IGP</span>
                    {/if}
                  </p>
                </div>
                <div class="side">
                  {#if quake?.largest_intensity !== null && quake?.largest_intensity !== undefined}
                    <span class="t-label-md degree">Intensidad {formatIntensity(quake.largest_intensity)}</span>
                  {/if}
                  <time class="t-body-sm muted num" datetime={event.origin} title={formatWhen(origin)}>
                    {formatPeruClock(origin)}
                  </time>
                </div>
                <ArrowIcon class="arrow" />
              </a>
            </li>
          {/each}
        </ul>
      </section>
    {/each}
    {#if data.pages > 1}
      <nav class="pages gutter t-body-sm" aria-label="Páginas de sismos">
        {#if data.page > 1}
          <a href={data.page === 2 ? "/events" : `/events?page=${data.page - 1}`} rel="prev">← Más recientes</a>
        {:else}
          <span></span>
        {/if}
        <span class="muted num">Página {data.page} de {data.pages}</span>
        {#if data.page < data.pages}
          <a href="/events?page={data.page + 1}" rel="next">Anteriores →</a>
        {:else}
          <span></span>
        {/if}
      </nav>
    {/if}
  {/if}
  <div class="gutter"><QuakeSource /></div>
</div>

<style>
  .feed {
    color: var(--ink);
    text-decoration: underline;
    text-underline-offset: 3px;
  }

  .day {
    padding-block: 24px 8px;
    border-bottom: 1px solid var(--border-faint);
    color: var(--ink-alpha-64);
  }

  li + li {
    border-top: 1px solid var(--border-faint);
  }

  li:last-child {
    border-bottom: 1px solid var(--border-faint);
  }

  .in-range {
    display: block;
    width: fit-content;
    margin-block: 4px;
    padding: 2px 6px;
    border: 1px solid var(--tide-100);
    border-radius: 4px;
    color: var(--tide-ink);
  }

  /* An offer weighs less than a forecast that already exists. */
  .in-range.quiet {
    border-color: var(--border-muted);
    color: var(--ink-alpha-64);
  }

  .pages {
    display: flex;
    align-items: center;
    justify-content: space-between;
    gap: 16px;
    padding-block: 24px;
  }

  .pages a {
    display: inline-flex;
    min-height: 44px;
    align-items: center;
    color: var(--tide-ink);
  }

  .pages a:hover {
    text-decoration: underline;
  }

  .empty {
    padding-block: 32px;
  }

  .row {
    display: flex;
    min-height: 88px;
    align-items: center;
    gap: 16px;
    padding-block: 14px;
    transition: background-color 0.15s;
  }

  .row:hover {
    background: var(--ink-alpha-2);
  }

  .main {
    min-width: 0;
    flex: 1;
  }

  /* A phone shows what tells one earthquake from another; its page has the rest. */
  .extra,
  .in-range.quiet {
    display: none;
  }

  @media (min-width: 640px) {
    .extra {
      display: inline;
    }

    .in-range,
    .in-range.quiet {
      display: inline-block;
      margin: 0 0 0 8px;
      vertical-align: 2px;
    }

    .title,
    .detail {
      overflow: hidden;
      text-overflow: ellipsis;
      white-space: nowrap;
    }
  }

  .coords {
    font-weight: 400;
  }

  .muted {
    color: var(--ink-alpha-64);
  }

  .warn {
    color: var(--warn);
  }

  .side {
    display: flex;
    flex-shrink: 0;
    flex-direction: column;
    align-items: flex-end;
    gap: 2px;
  }

  .degree {
    font-variant-numeric: tabular-nums;
  }

  .row :global(.arrow) {
    display: none;
    flex-shrink: 0;
    color: var(--ink-alpha-48);
    transition:
      transform 0.2s,
      color 0.2s;
  }

  .row:hover :global(.arrow) {
    color: var(--ink);
    transform: translateX(2px);
  }

  @media (min-width: 640px) {
    .row :global(.arrow) {
      display: block;
    }
  }
</style>
