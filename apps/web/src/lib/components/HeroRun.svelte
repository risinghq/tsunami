<script lang="ts">
  import { onMount } from "svelte";

  import { formatDuration } from "#lib/arrivals.js";
  import {
    finalFrame,
    heroArrivals,
    heroRun,
    heroRunSeenKey,
    heroStages,
    runFrame,
    runLength,
  } from "#lib/hero-run.js";
  import { prefersReducedMotion, watchVisible } from "#lib/visible.js";

  import ScrambleText from "./ScrambleText.svelte";
  import DotSpinner from "./ui/DotSpinner.svelte";

  /** How far the replay's wave has travelled, 0..1, for the art behind the hero. */
  let { travel = $bindable(1) }: { travel?: number } = $props();

  const rows = heroArrivals.slice(0, 6);
  const rest = heroArrivals.length - rows.length;
  const farthest = heroArrivals[heroArrivals.length - 1].minutes;
  const length = runLength(rows.length);

  /** Milliseconds into the replay, or null while the card rests on the finished run. */
  let elapsed = $state<number | null>(null);
  const frame = $derived(
    elapsed === null ? finalFrame(rows.length) : runFrame(elapsed, rows.length),
  );

  $effect(() => {
    travel = frame.travel;
  });

  let card: HTMLElement;
  let visible = false;
  let raf = 0;
  let last = 0;

  // A late frame (a busy main thread, a tab coming back) advances at most 50ms,
  // so the replay never skips a stage.
  function tick(now: number) {
    if (elapsed === null) return;
    const next = elapsed + Math.min(now - last, 50);
    last = now;
    if (next >= length) {
      elapsed = null;
      raf = 0;
      return;
    }
    elapsed = next;
    raf = requestAnimationFrame(tick);
  }

  function resume() {
    if (elapsed === null || raf !== 0) return;
    last = performance.now();
    raf = requestAnimationFrame(tick);
  }

  function pause() {
    cancelAnimationFrame(raf);
    raf = 0;
  }

  function replay() {
    pause();
    elapsed = 0;
    if (visible) resume();
  }

  function firstVisit(): boolean {
    try {
      if (sessionStorage.getItem(heroRunSeenKey)) return false;
      sessionStorage.setItem(heroRunSeenKey, "1");
      return true;
    } catch {
      return false;
    }
  }

  onMount(() => {
    const root = document.documentElement;
    const gated = root.dataset.heroRun === "pending";
    delete root.dataset.heroRun;
    if ((firstVisit() || gated) && !prefersReducedMotion()) elapsed = 0;
    const stop = watchVisible(
      card,
      (now) => {
        visible = now;
        if (now) resume();
        else pause();
      },
      0.35,
    );
    return () => {
      stop();
      pause();
    };
  });
</script>

<figure class="run" bind:this={card}>
  <div class="head">
    <p class="t-label-md title">Simulación de ejemplo</p>
    <span class="status t-mono-xs" class:done={frame.stage === 2}>
      {#if frame.stage === 2}
        <span class="mark" aria-hidden="true"></span>
      {:else}
        <DotSpinner />
      {/if}
      <ScrambleText text={heroStages[frame.stage]} />
    </span>
  </div>
  <dl class="params t-mono-xs num">
    <div><dt>Mw</dt><dd>{heroRun.mw}</dd></div>
    <div><dt>Prof.</dt><dd>{heroRun.depthKm} km</dd></div>
    <div><dt>Epicentro</dt><dd>{-heroRun.lat}°S {-heroRun.lon}°O</dd></div>
  </dl>
  <ol class="rows" aria-label="Llegada de la primera ola por puerto">
    {#each rows as row, index (row.port)}
      {@const state = frame.rows[index]}
      <li class:pending={!state.shown}>
        <span class="t-label-md port">{row.port}</span>
        <span class="track" aria-hidden="true">
          <span class="bar" style:--fraction={row.minutes / farthest}></span>
        </span>
        <span class="t-body-md num minutes" class:flash={state.flash}>
          {formatDuration(Math.round(row.minutes * state.count))}
        </span>
      </li>
    {/each}
  </ol>
  <figcaption class="foot">
    <p class="t-body-sm muted">
      Y {rest} puertos más. Resultado real del modelo DHN.
    </p>
    <button type="button" class="replay t-label-md" onclick={replay}>Repetir</button>
  </figcaption>
</figure>

<style>
  .run {
    display: flex;
    flex-direction: column;
    margin: 0;
    padding: 20px;
    border-radius: 20px;
    background: var(--surface);
    box-shadow: var(--surface-shadow);
  }

  .head {
    display: flex;
    align-items: center;
    justify-content: space-between;
    gap: 12px;
  }

  .title {
    white-space: nowrap;
  }

  /* Monospace, so the label keeps its width while it scrambles. */
  .status {
    display: inline-flex;
    align-items: center;
    gap: 6px;
    color: var(--ink-alpha-64);
    text-transform: uppercase;
    white-space: nowrap;
  }

  .status.done {
    color: var(--ink);
  }

  /* Same footprint as the spinner, so the label does not move when the run ends. */
  .mark {
    width: 8px;
    height: 8px;
    margin-inline: 6px;
    background: var(--ok);
  }

  .params {
    display: flex;
    flex-wrap: wrap;
    gap: 4px 16px;
    margin: 12px 0 0;
    padding-bottom: 12px;
    border-bottom: 1px solid var(--border-faint);
    color: var(--ink-alpha-64);
  }

  .params div {
    display: flex;
    gap: 6px;
  }

  .params dd {
    margin: 0;
    color: var(--ink);
  }

  .rows {
    margin: 0;
    padding: 0;
    list-style: none;
  }

  li {
    display: grid;
    grid-template-columns: 88px 1fr 64px;
    align-items: center;
    gap: 12px;
    padding-block: 8px;
    transition:
      opacity 0.3s ease-out,
      translate var(--duration-spring-snap) var(--ease-spring-snap);
  }

  li + li {
    border-top: 1px solid var(--border-faint);
  }

  .track {
    height: 4px;
    border-radius: 2px;
    background: var(--ink-alpha-6);
  }

  .bar {
    display: block;
    height: 100%;
    border-radius: inherit;
    background: var(--heat-100);
    transform: scaleX(var(--fraction));
    transform-origin: left;
    transition: transform var(--duration-spring-snap) var(--ease-spring-snap);
  }

  .minutes {
    text-align: right;
    transition: color 0.8s ease-out;
  }

  /* The accent arrives fast and leaves slowly, so the eye catches the moment the count lands. */
  .minutes.flash {
    color: var(--heat-ink);
    transition-duration: 0.1s;
  }

  li.pending {
    opacity: 0;
    translate: 0 4px;
  }

  li.pending .bar {
    transform: scaleX(0);
  }

  .foot {
    display: flex;
    align-items: center;
    justify-content: space-between;
    gap: 16px;
    padding-top: 12px;
    border-top: 1px solid var(--border-faint);
  }

  .muted {
    color: var(--ink-alpha-64);
  }

  .replay {
    flex: none;
    min-height: 32px;
    padding-inline: 10px;
    border-radius: 6px;
    color: var(--heat-ink);
    transition:
      background-color 0.2s,
      scale 0.1s;
  }

  .replay:hover {
    background: var(--heat-12);
  }

  .replay:active {
    scale: 0.97;
  }

  /* Before hydration, the head script marks a page whose replay will play: hide the
     finished frame the server sent so the reader never sees the result rewind. */
  :global(html[data-hero-run="pending"]) .status,
  :global(html[data-hero-run="pending"]) li {
    opacity: 0;
  }

  @media (pointer: coarse) {
    .replay {
      min-height: 44px;
    }
  }

  /* Reduced motion rests on the finished run, so there is nothing to replay. */
  @media (prefers-reduced-motion: reduce) {
    .replay {
      display: none;
    }
  }
</style>
