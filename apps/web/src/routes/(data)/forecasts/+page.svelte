<script lang="ts">
  import { invalidateAll } from "$app/navigation";

  import PageHeader from "#lib/components/PageHeader.svelte";
  import ArrowIcon from "#lib/components/ui/ArrowIcon.svelte";
  import Status from "#lib/components/ui/Status.svelte";
  import { formatMagnitude, formatWhen } from "#lib/format.js";
  import { EVENTS_DOC_URL } from "#lib/links.js";

  let { data } = $props();

  // The quake service queues a forecast minutes after USGS lists a large
  // offshore earthquake, so the list refreshes itself while it stays open.
  $effect(() => {
    const timer = setInterval(() => void invalidateAll(), 60_000);
    return () => clearInterval(timer);
  });
</script>

<svelte:head><title>Pronósticos · Tsunami</title></svelte:head>

<PageHeader compact>
  {#snippet title()}Pronósticos{/snippet}
  {#snippet description()}
    Simulaciones de tsunami que corren solas para cada sismo grande en el mar que publica el USGS. No son alertas
    oficiales.
  {/snippet}
</PageHeader>

<div class="page-content">
  {#if data.forecasts.length === 0}
    <div class="gutter empty">
      <h2 class="t-h4">Ningún pronóstico en curso</h2>
      <p class="t-body-md muted">
        Uno empieza solo cuando el USGS publica un sismo de magnitud 7 o más en el mar, ocurrido en los últimos tres
        días y dentro de la batimetría del modelo. Corre otra vez cuando el USGS publica el tensor de momento.
      </p>
      <ul class="next">
        <li>
          <a href={data.user ? "/new" : "/"} class="t-label-md">
            Estimar la llegada de un sismo <ArrowIcon />
          </a>
        </li>
        <li>
          <a href={EVENTS_DOC_URL} rel="external" class="t-label-md">
            Ver el modelo contra las boyas <ArrowIcon />
          </a>
        </li>
      </ul>
    </div>
  {:else}
    <ul>
      {#each data.forecasts as forecast (forecast.event)}
        {@const origin = new Date(forecast.origin)}
        <li>
          <a href="/forecasts/{forecast.event}" class="row gutter">
            <div class="main">
              <p class="t-label-lg num title">
                M {formatMagnitude(forecast.magnitude)}
                <span class="muted place">· {forecast.place}</span>
              </p>
              <p class="t-body-sm muted detail num">
                {Math.round(forecast.depth)} km de profundidad ·
                {forecast.fault === "usgs" ? "falla del tensor del USGS" : "falla provisional"}
              </p>
            </div>
            <div class="side">
              <Status status={forecast.status} />
              <time class="t-body-sm muted" datetime={forecast.origin} title={origin.toLocaleString("es-PE")}>
                {formatWhen(origin)}
              </time>
            </div>
            <ArrowIcon class="arrow" />
          </a>
        </li>
      {/each}
    </ul>
  {/if}
</div>

<style>
  li + li {
    border-top: 1px solid var(--border-faint);
  }

  li:last-child {
    border-bottom: 1px solid var(--border-faint);
  }

  .empty {
    display: flex;
    max-width: 64ch;
    flex-direction: column;
    gap: 12px;
    padding-block: 40px;
  }

  .next {
    margin-top: 8px;
  }

  .next li {
    border: 0;
  }

  .next a {
    display: inline-flex;
    min-height: 44px;
    align-items: center;
    gap: 6px;
    color: var(--tide-ink);
  }

  .next a:hover {
    text-decoration: underline;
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

  .title,
  .detail {
    overflow: hidden;
    text-overflow: ellipsis;
    white-space: nowrap;
  }

  .place {
    font-weight: 400;
  }

  .muted {
    color: var(--ink-alpha-64);
  }

  .side {
    display: flex;
    flex-shrink: 0;
    flex-direction: column;
    align-items: flex-end;
    gap: 2px;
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
