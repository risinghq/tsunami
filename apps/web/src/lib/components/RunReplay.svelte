<script lang="ts">
  import data from "../data/pisco-2007.json";
  import framesUrl from "../data/pisco-2007.frames?url";
  import ReplayRecord from "./ReplayRecord.svelte";
  import ReplaySea from "./ReplaySea.svelte";
  import { formatDuration } from "#lib/arrivals.js";
  import { formatHeight } from "#lib/format.js";
  import { CREST, FULL_COLOUR_METRES, readFrames, type Replay, TROUGH } from "#lib/replay.js";
  import type { Frames } from "#lib/surface-frames.js";
  import { prefersReducedMotion, watchVisible } from "#lib/visible.js";

  const replay: Replay = data;
  const EPICENTRE = { lat: -13.39, lon: -76.6 };
  const FRAME_MS = 160;
  const LAST = replay.sea.count - 1;
  /** An hour after the earthquake, with the wave along half the coast: what shows until it plays. */
  const STILL_FRAME = replay.sea.time.indexOf(3600);

  let root = $state<HTMLDivElement>();
  let frames = $state.raw<Frames>();
  let failed = $state(false);
  let visible = $state(false);
  let playing = $state(false);
  let frame = $state(STILL_FRAME);
  let chosen = $state("Callao");
  let playedOnce = false;

  const port = $derived(replay.ports.find(({ name }) => name === chosen) ?? replay.ports[0]);
  const second = $derived(replay.sea.time[frame]);

  async function load() {
    failed = false;
    try {
      const response = await fetch(framesUrl);
      if (!response.ok) throw new Error(`The snapshots answered ${response.status}`);
      frames = await readFrames(replay.sea, await response.blob());
    } catch {
      failed = true;
      return;
    }
    if (!prefersReducedMotion()) play();
  }

  function play() {
    if (frame === LAST || !playedOnce) frame = 0;
    playedOnce = true;
    playing = true;
  }

  $effect(() => {
    if (!root) return;
    let asked = false;
    return watchVisible(root, (now) => {
      visible = now;
      if (!now || asked) return;
      asked = true;
      void load();
    });
  });

  // One pass, then it stops on the last snapshot.
  $effect(() => {
    if (!playing || !visible) return;
    const timer = setInterval(() => {
      if (frame < LAST) frame++;
      else playing = false;
    }, FRAME_MS);
    return () => clearInterval(timer);
  });

  const pick = (name: string) => (chosen = name);
</script>

<div bind:this={root} class="replay">
  <div class="sea">
    <ReplaySea
      header={replay.sea}
      {frames}
      {frame}
      epicentre={EPICENTRE}
      ports={replay.ports}
      {port}
      onpick={pick}
    />
    {#if failed}
      <p class="failed t-body-md">
        No se pudo leer la simulación.
        <button type="button" onclick={load}>Reintentar</button>
      </p>
    {/if}
  </div>

  <div class="side">
    <div class="player">
      <button
        type="button"
        class="play"
        disabled={!frames}
        aria-label={playing ? "Pausar" : "Reproducir"}
        onclick={() => (playing ? (playing = false) : play())}
      >
        <svg viewBox="0 0 16 16" aria-hidden="true">
          <path d={playing ? "M4 3h3v10H4zM9 3h3v10H9z" : "M4 2.5v11l9-5.5z"} />
        </svg>
      </button>
      <label class="time">
        <span class="moment">
          <span class="t-h5 num">{formatDuration(second / 60)}</span>
          <span class="t-body-sm muted">después del sismo</span>
        </span>
        <input
          type="range"
          min={0}
          max={LAST}
          step={1}
          bind:value={frame}
          oninput={() => (playing = false)}
          aria-valuetext="{formatDuration(second / 60)} después del sismo"
        />
      </label>
    </div>
    <p class="key t-body-sm muted">
      <span><span class="swatch" style:background="rgb({CREST.join(' ')})"></span>El mar sube</span>
      <span><span class="swatch" style:background="rgb({TROUGH.join(' ')})"></span>El mar baja</span>
      <span>Color pleno: {formatHeight(FULL_COLOUR_METRES)} o más</span>
    </p>
    <div class="record">
      <ReplayRecord time={replay.time} ports={replay.ports} {port} {second} onpick={pick} />
    </div>
  </div>
</div>

<style>
  .replay {
    display: grid;
    gap: 32px;
  }

  .sea {
    position: relative;
    min-width: 0;
  }

  .side {
    min-width: 0;
  }

  .failed {
    position: absolute;
    top: 16px;
    left: 0;
  }

  .failed button {
    min-height: 44px;
    color: var(--tide-ink);
    text-decoration: underline;
  }

  .player {
    display: flex;
    align-items: flex-end;
    gap: 16px;
  }

  .play {
    display: grid;
    width: 48px;
    height: 48px;
    flex: none;
    place-items: center;
    border-radius: 12px;
    background: var(--ink);
    color: var(--surface);
    cursor: pointer;
    transition: opacity 0.15s;
  }

  .play:hover {
    opacity: 0.85;
  }

  .play:disabled {
    cursor: default;
    opacity: 0.4;
  }

  .play:focus-visible {
    outline: 2px solid var(--tide-100);
    outline-offset: 2px;
  }

  .play svg {
    width: 18px;
    height: 18px;
    fill: currentColor;
  }

  .time {
    display: flex;
    min-width: 0;
    flex: 1;
    flex-direction: column;
    gap: 4px;
  }

  .moment {
    display: flex;
    align-items: baseline;
    gap: 6px;
    white-space: nowrap;
  }

  .time input {
    width: 100%;
    height: 24px;
    accent-color: var(--tide-100);
  }

  /* 44px to the finger, 24px in the layout. */
  @media (pointer: coarse) {
    .time input {
      height: 44px;
      margin-block: -10px;
    }
  }

  .num {
    font-variant-numeric: tabular-nums;
  }

  .muted {
    color: var(--ink-alpha-64);
  }

  .key {
    display: flex;
    flex-wrap: wrap;
    gap: 4px 20px;
    margin-top: 16px;
  }

  .key > span {
    display: inline-flex;
    align-items: center;
    gap: 6px;
  }

  .swatch {
    width: 10px;
    height: 10px;
    border-radius: 2px;
  }

  .record {
    margin-top: 40px;
    padding-top: 32px;
    border-top: 1px solid var(--border-faint);
  }

  @media (min-width: 996px) {
    .replay {
      grid-template-columns: 1fr 1fr;
      align-items: center;
      gap: 72px;
    }
  }
</style>
