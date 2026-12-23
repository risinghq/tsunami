<script lang="ts">
  import { portArrivals } from "#lib/arrivals.js";
  import ArrivalTable from "#lib/components/ArrivalTable.svelte";
  import QuakeCard from "#lib/components/QuakeCard.svelte";
  import QuakeTabs, { type Preset } from "#lib/components/QuakeTabs.svelte";
  import SeaMap from "#lib/components/SeaMap.svelte";
  import ArrowIcon from "#lib/components/ui/ArrowIcon.svelte";
  import { EstimateView } from "#lib/estimate-view.svelte.js";
  import { formatMagnitude, formatWhen } from "#lib/format.js";
  import { REPO_URL } from "#lib/links.js";
  import type { Place } from "#lib/pacific.js";
  import { canSimulate, type EarthquakeForm } from "#lib/schema/earthquake.js";

  interface Quake {
    number: number;
    magnitude: number;
    origin: string;
  }

  let {
    presets,
    latest,
    signedIn,
  }: { presets: Preset[]; latest: Quake | undefined; signedIn: boolean } = $props();

  let picked = $state(0);
  /** The visitor's own quake, once they change a preset. */
  let own = $state.raw<EarthquakeForm>();
  const quake = $derived(own ?? presets[picked].values);

  const estimate = new EstimateView(() => (canSimulate(quake) ? quake : null));
  const shown = $derived(estimate.shown);
  const arrivals = $derived(
    shown && !estimate.stale ? portArrivals(shown.preview.travel_times, shown.input.origin) : [],
  );

  /** A quake the visitor changes is no longer the historical one, so it happens now. */
  function edit(change: Partial<EarthquakeForm>) {
    const datetime = own?.datetime ?? new Date().toISOString().slice(0, 16);
    own = { ...quake, datetime, ...change };
  }

  function pick(index: number) {
    own = undefined;
    picked = index;
  }

  const move = ({ lat, lon }: Place) =>
    edit({ latitude: Number(lat.toFixed(2)), longitude: Number(lon.toFixed(2)) });

  const COLUMN = 1112;
  const CARD = 280;

  /** Room to the right of the southernmost port for its name and time. */
  const LAST_LABEL = 152;
  /** The least distance from the column's left that keeps the coast off the headline. */
  const PAST_TITLE = 526;

  /** From Ecuador to the south of Chile. On a wide window Peru lies between the headline and the card. */
  function frame(width: number) {
    const parallels = { north: 4, south: -39, lon: -70.3 };
    if (width < 996) return { ...parallels, x: Math.min(width * 0.68, width - LAST_LABEL) };
    const column = Math.min(COLUMN, width - 32);
    const left = (width - column) / 2;
    return { ...parallels, x: left + Math.max(column - CARD - 24 - LAST_LABEL, PAST_TITLE) };
  }
</script>

<section class="hero" aria-labelledby="hero-title">
  <div class="stage">
    <div class="intro gutter">
      {#if latest}
        <a class="badge t-body-sm" href="/events/{latest.number}">
          <span class="dot" aria-hidden="true"></span>
          Último sismo · <span class="num">M {formatMagnitude(latest.magnitude)}</span> ·
          {formatWhen(new Date(latest.origin))}
          <ArrowIcon />
        </a>
      {:else}
        <a class="badge t-body-sm" href={REPO_URL}>Código abierto · MIT <ArrowIcon /></a>
      {/if}
      <h1 id="hero-title" class="t-h1">
        Tiempos de llegada de tsunami <span class="accent">para la costa del Perú</span>
      </h1>
      <p class="t-body-xl lead">
        Mueva el epicentro en el mapa y vea cuánto tarda la primera ola en llegar a 17 puertos.
      </p>
      <a href="/docs" class="t-label-md how">Cómo funciona <ArrowIcon /></a>
    </div>

    <div class="sea">
      <SeaMap
        epicentre={{ lat: quake.latitude, lon: quake.longitude }}
        {arrivals}
        {frame}
        onpick={move}
      />
    </div>

    <div class="card">
      <QuakeCard {quake} {estimate} {signedIn} onedit={edit} />
    </div>
  </div>

  <div class="console">
    <QuakeTabs {presets} picked={own ? null : picked} onpick={pick} />
    <div class="result gutter" class:stale={estimate.stale}>
      {#if shown}
        <ArrivalTable travelTimes={shown.preview.travel_times} origin={shown.input.origin} limit={5} />
      {/if}
    </div>
    <p class="t-body-sm muted strip gutter">
      Estimado por el método de la DHN. Acepta sismos de 6.5 a 9.5 Mw, hasta 700 km de profundidad, entre 60°S y 61°N.
      No es una alerta oficial: las emite la DHN.
    </p>
  </div>
</section>

<style>
  .stage {
    position: relative;
    display: flex;
    flex-direction: column;
  }

  .intro {
    display: flex;
    flex-direction: column;
    align-items: flex-start;
    gap: 20px;
    padding-block: 40px 24px;
  }

  /* The body clips sideways overflow, so the sea reaches the window's edges. */
  .sea {
    position: relative;
    left: 50%;
    width: 100vw;
    height: 400px;
    transform: translateX(-50%);
  }

  .card {
    position: relative;
    margin: -24px 0 16px;
  }

  .badge::after {
    position: absolute;
    inset: -6px 0;
    content: "";
  }

  .badge {
    position: relative;
    display: inline-flex;
    min-height: 32px;
    align-items: center;
    gap: 8px;
    padding: 0 12px 0 10px;
    border-radius: 999px;
    background: var(--surface);
    box-shadow: var(--float-shadow);
    color: var(--ink);
  }

  .badge :global(svg),
  .how :global(svg) {
    color: var(--tide-ink);
    transition: transform 0.3s var(--ease-disclosure);
  }

  .badge:hover :global(svg),
  .how:hover :global(svg) {
    transform: translateX(3px);
  }

  .dot {
    width: 6px;
    height: 6px;
    border-radius: 50%;
    background: var(--tide-100);
    animation: pulse 2s ease-out infinite;
  }

  @keyframes pulse {
    from {
      box-shadow: 0 0 0 0 var(--tide-24);
    }

    to {
      box-shadow: 0 0 0 8px transparent;
    }
  }

  h1 {
    max-width: 12ch;
    text-wrap: balance;
  }

  .accent,
  .how {
    color: var(--tide-ink);
  }

  .lead {
    max-width: 30ch;
    color: var(--ink-alpha-64);
    text-wrap: pretty;
  }

  .how {
    display: inline-flex;
    min-height: 44px;
    align-items: center;
    gap: 6px;
  }

  .console {
    position: relative;
  }

  .console::before,
  .console::after {
    position: absolute;
    left: calc(50% - 50vw);
    width: 100vw;
    height: 1px;
    background: var(--border-faint);
    content: "";
  }

  .console::before {
    top: 0;
  }

  .console::after {
    bottom: -1px;
  }

  /* As tall as five ports, so the page does not move when the first answer arrives. */
  .result {
    min-height: 357px;
    padding-block: 24px;
    transition: opacity 0.2s;
  }

  .result.stale {
    opacity: 0.5;
  }

  .strip {
    padding-block: 20px;
    border-top: 1px solid var(--border-faint);
  }

  .muted {
    color: var(--ink-alpha-64);
  }

  @media (min-width: 996px) {
    .stage {
      min-height: clamp(620px, 100svh - var(--header-height) - 96px, 860px);
      justify-content: center;
    }

    /* The sea under the headline takes the pointer. */
    .intro {
      position: relative;
      z-index: 1;
      width: 520px;
      padding-block: 48px;
      pointer-events: none;
    }

    .intro > * {
      pointer-events: auto;
    }

    /* The sea fades under the headline, so no ring runs behind a letter. */
    .sea {
      position: absolute;
      inset: 0 auto 0 50%;
      height: auto;
      mask-image: linear-gradient(to right, #0003, #0003 calc(50% - 120px), black calc(50% + 40px));
    }

    /* Held from the top, so opening the exact figures never moves what the reader clicked. */
    .card {
      position: absolute;
      top: calc(50% - 226px);
      right: 24px;
      z-index: 3;
      width: 280px;
      margin: 0;
    }

    .result {
      min-height: 440px;
      padding-block: 40px 32px;
    }
  }

  @media (prefers-reduced-motion: reduce) {
    .dot {
      animation: none;
    }
  }
</style>
