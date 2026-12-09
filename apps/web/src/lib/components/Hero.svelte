<script lang="ts">
  import AsciiSwell from "#lib/components/AsciiSwell.svelte";
  import CornerConnector from "#lib/components/CornerConnector.svelte";
  import EstimateTool, { type Preset } from "#lib/components/EstimateTool.svelte";
  import ArrowIcon from "#lib/components/ui/ArrowIcon.svelte";
  import { formatMagnitude, formatWhen } from "#lib/format.js";
  import { REPO_URL } from "#lib/links.js";

  interface Quake {
    number: number;
    magnitude: number;
    origin: string;
  }

  let { presets, latest }: { presets: Preset[]; latest: Quake | undefined } = $props();
</script>

<section class="hero" aria-labelledby="hero-title">
  <div class="swell">
    <AsciiSwell columns={280} rows={40} />
  </div>

  <div class="intro gutter">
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
    <h1 id="hero-title" class="t-h1">¿Cuándo llega <span class="accent">la ola</span>?</h1>
    <p class="t-body-xl lead">Elija un sismo. Vea la primera ola en 17 puertos, de La Cruz a Arica.</p>
  </div>

  <div class="console">
    <div class="rule top" aria-hidden="true"></div>
    <CornerConnector class="corner start" />
    <CornerConnector class="corner end" />
    <div class="gutter card-wrap">
      <EstimateTool {presets} />
    </div>
    <div class="rule bottom" aria-hidden="true"></div>
  </div>
</section>

<style>
  .hero {
    position: relative;
    overflow-x: clip;
  }

  /* The sea fills the hero's upper half and fades out at every edge. */
  .swell {
    position: absolute;
    top: 0;
    left: 50%;
    opacity: 0.5;
    pointer-events: none;
    transform: translateX(-50%);
    mask-image: radial-gradient(ellipse 60% 70% at 50% 45%, black 30%, transparent 100%);
  }

  .intro {
    position: relative;
    display: flex;
    flex-direction: column;
    align-items: center;
    gap: 20px;
    padding-block: 64px 48px;
    text-align: center;
  }

  .intro > * {
    animation: rise 0.9s var(--ease-disclosure) both;
  }

  .intro > :nth-child(2) {
    animation-delay: 80ms;
  }

  .intro > :nth-child(3) {
    animation-delay: 160ms;
  }

  .console {
    position: relative;
    padding-block: 32px 56px;
    animation: rise 1s var(--ease-disclosure) 240ms both;
  }

  @keyframes rise {
    from {
      opacity: 0;
      filter: blur(6px);
      transform: translateY(12px);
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
  }

  h1 {
    max-width: 14ch;
    text-wrap: balance;
  }

  .accent {
    color: var(--tide-ink);
  }

  .lead {
    max-width: 34ch;
    color: var(--ink-alpha-64);
    text-wrap: balance;
  }

  .card-wrap {
    position: relative;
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
      padding-block: 96px 56px;
    }

    .console {
      padding-block: 40px 64px;
    }
  }

  @media (min-width: 996px) {
    .intro {
      padding-block: 128px 72px;
    }
  }
</style>
