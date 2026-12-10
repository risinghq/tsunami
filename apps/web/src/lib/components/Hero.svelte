<script lang="ts">
  import CornerConnector from "#lib/components/CornerConnector.svelte";
  import EstimateTool, { type Preset } from "#lib/components/EstimateTool.svelte";
  import WaveGrid from "#lib/components/WaveGrid.svelte";
  import ArrowIcon from "#lib/components/ui/ArrowIcon.svelte";
  import Button from "#lib/components/ui/Button.svelte";
  import { formatMagnitude, formatWhen } from "#lib/format.js";
  import { REPO_URL } from "#lib/links.js";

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

  let intro = $state<HTMLElement>();
</script>

<section class="hero" aria-labelledby="hero-title">
  <div class="intro gutter" bind:this={intro}>
    <div class="sea">
      <WaveGrid target={intro} />
    </div>

    {#if latest}
      <a class="badge t-body-sm" href="/quakes/{latest.number}">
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
      Con magnitud, profundidad y epicentro, la hora de la primera ola en 17 puertos, de La Cruz a Arica.
    </p>
    <div class="ctas">
      {#if signedIn}
        <Button href="/new">Abrir la app</Button>
      {:else}
        <Button href="/signup">Crear cuenta</Button>
      {/if}
      <Button href="/docs" variant="tertiary">Cómo funciona</Button>
    </div>
  </div>

  <div class="console">
    <div class="rule top" aria-hidden="true"></div>
    <CornerConnector class="corner start" />
    <CornerConnector class="corner end" />
    <EstimateTool {presets} {signedIn} />
    <div class="rule bottom" aria-hidden="true"></div>
  </div>
</section>

<style>
  /* The body clips sideways overflow, so the rules and the sea reach the window's edges. */
  .hero {
    position: relative;
  }

  .intro {
    position: relative;
    display: flex;
    flex-direction: column;
    align-items: center;
    gap: 24px;
    padding-block: 96px;
    isolation: isolate;
    text-align: center;
  }

  /* The lattice runs past the column to the window's edges and fades out at
     every side, so the headline sits on open sea. */
  .sea {
    position: absolute;
    inset: 0 auto 0 50%;
    z-index: -1;
    width: 100vw;
    transform: translateX(-50%);
    /* The copy sits in a clear well, so the rings frame it and never run
       under a letter. */
    mask-image:
      radial-gradient(ellipse 40% 60% at 50% 52%, transparent 50%, black 95%),
      linear-gradient(to bottom, transparent, black 15%, black 70%, transparent);
    mask-composite: intersect;
  }

  .intro > :not(.sea) {
    animation: rise 0.9s var(--ease-disclosure) both;
  }

  .intro > :nth-child(3) {
    animation-delay: 90ms;
  }

  .intro > :nth-child(4) {
    animation-delay: 180ms;
  }

  .console {
    position: relative;
    /* Backwards fill only: a finished animation that kept its fill would hold
       the console in its own stacking layer, under the fixed page rails. */
    animation: rise 1s var(--ease-disclosure) 280ms backwards;
  }

  @keyframes rise {
    from {
      opacity: 0;
      filter: blur(8px);
      transform: translateY(20px);
    }
  }

  .badge {
    display: inline-flex;
    min-height: 32px;
    align-items: center;
    gap: 8px;
    padding: 0 12px 0 10px;
    border-radius: 999px;
    background: var(--surface);
    box-shadow: var(--float-shadow);
    color: var(--ink);
    transition: box-shadow 0.2s;
  }

  .badge :global(svg) {
    color: var(--tide-ink);
    transition: transform 0.3s var(--ease-disclosure);
  }

  .badge:hover :global(svg) {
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
    max-width: 18ch;
    text-wrap: balance;
  }

  .accent {
    color: var(--tide-ink);
  }

  .lead {
    max-width: 38ch;
    color: var(--ink-alpha-64);
    text-wrap: balance;
  }

  .ctas {
    position: relative;
    display: flex;
    flex-wrap: wrap;
    justify-content: center;
    gap: 12px;
  }

  .rule {
    position: absolute;
    left: calc(50% - 50vw);
    width: 100vw;
    height: 1px;
    background: var(--border-faint);
  }

  .rule.top {
    top: 0;
  }

  .rule.bottom {
    bottom: -1px;
  }

  .console :global(.corner) {
    position: absolute;
    top: -10px;
    z-index: 1;
    contain: layout paint;
  }

  .console :global(.corner.start) {
    left: -10.5px;
  }

  .console :global(.corner.end) {
    right: -10.5px;
  }

  @media (min-width: 640px) {
    .intro {
      padding-block: 144px 128px;
    }
  }

  /* On a desktop the intro fills most of the first screen, so the tool starts
     near the fold instead of crowding the headline. */
  @media (min-width: 996px) {
    .intro {
      min-height: min(78vh, 760px);
      justify-content: center;
      padding-block: 176px 160px;
    }
  }

  @media (prefers-reduced-motion: reduce) {
    .intro > :not(.sea),
    .console,
    .dot {
      animation: none;
    }
  }
</style>
