<script lang="ts">
  import { page } from "$app/state";

  import ForecastDetails from "#lib/components/ForecastDetails.svelte";
  import ShakingDetails from "#lib/components/ShakingDetails.svelte";
  import ArrowIcon from "#lib/components/ui/ArrowIcon.svelte";
  import { formatCoordinates, formatMagnitude } from "#lib/format.js";

  let { data } = $props();

  const event = $derived(data.event);
  const quake = $derived(event.quake);
  const forecast = $derived(event.forecast);
  const magnitude = $derived(quake?.magnitude ?? forecast?.magnitude ?? 0);
  const place = $derived(forecast?.place ?? (quake ? formatCoordinates(quake.lat, quake.lon) : ""));

  // The tab lives in the URL so a link can open either view; the load reads only the id, so
  // switching tabs fetches nothing.
  const SHAKING = "sacudimiento";
  const tab = $derived(forecast && page.url.searchParams.get("vista") !== SHAKING ? "tsunami" : SHAKING);
</script>

<svelte:head>
  <title>M {formatMagnitude(magnitude)} · Sismos · Tsunami</title>
</svelte:head>

{#snippet header()}
  <header class="head">
    <a href="/events" class="back t-body-sm"><ArrowIcon class="back-arrow" /> Sismos</a>
    <h1 id="event-title" class="t-h4">
      M {formatMagnitude(magnitude)}
      <span class="sr-only">en</span>
      <span class="place t-body-md muted">{place}</span>
    </h1>
    {#if quake && forecast}
      <nav class="tabs t-label-md" aria-label="Vista del sismo">
        <a
          href="?vista=tsunami"
          aria-current={tab === "tsunami" ? "page" : undefined}
          data-sveltekit-replacestate
          data-sveltekit-noscroll>Tsunami</a
        >
        <a
          href="?vista={SHAKING}"
          aria-current={tab === SHAKING ? "page" : undefined}
          data-sveltekit-replacestate
          data-sveltekit-noscroll>Sacudimiento</a
        >
      </nav>
    {/if}
  </header>
{/snippet}

{#if forecast && tab === "tsunami"}
  <ForecastDetails {forecast} {header} />
{:else if quake}
  <ShakingDetails {quake} {header} />
{/if}

<style>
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

  .place {
    display: block;
    margin-top: 2px;
    font-weight: 400;
  }

  .tabs {
    display: flex;
    gap: 4px;
    margin-top: 12px;
    padding: 4px;
    border: 1px solid var(--border-faint);
    border-radius: 10px;
  }

  .tabs a {
    display: flex;
    flex: 1;
    align-items: center;
    justify-content: center;
    min-height: 40px;
    border-radius: 6px;
    color: var(--ink-alpha-64);
    transition:
      color 0.15s,
      background-color 0.15s;
  }

  .tabs a:hover {
    color: var(--ink);
  }

  .tabs a[aria-current="page"] {
    background: var(--ink-alpha-6);
    color: var(--ink);
  }
</style>
