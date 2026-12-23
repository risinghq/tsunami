<script lang="ts">
  import { paintSea, type ReplayPort, shareOf } from "#lib/replay.js";
  import type { Frames, FramesHeader } from "#lib/surface-frames.js";

  let {
    header,
    frames,
    frame,
    epicentre,
    ports,
    port,
    onpick,
  }: {
    header: FramesHeader;
    /** The snapshots, once they are read. */
    frames: Frames | undefined;
    frame: number;
    epicentre: { lat: number; lon: number };
    ports: ReplayPort[];
    /** The chosen port. */
    port: ReplayPort;
    onpick: (name: string) => void;
  } = $props();

  const SEA_ALPHA = 0.05;
  const LAND_ALPHA = 0.16;
  /** The part of a cell's side left empty between squares. */
  const GAP = 0.25;

  let map = $state<HTMLDivElement>();
  let canvas = $state<HTMLCanvasElement>();
  /** Whole device pixels in a cell, so every square has the same size. */
  let cell = $state(0);
  let ink = $state("");

  const marks = $derived(ports.map((each) => ({ name: each.name, ...shareOf(header, each) })));
  const chosen = $derived(shareOf(header, port));
  const source = $derived(shareOf(header, epicentre));

  $effect(() => {
    if (!map) return;
    const node = map;
    const readInk = () => (ink = getComputedStyle(node).getPropertyValue("--ink").trim());
    readInk();
    const scheme = matchMedia("(prefers-color-scheme: dark)");
    scheme.addEventListener("change", readInk);
    const observer = new ResizeObserver(() => {
      cell = Math.max(1, Math.floor((node.clientWidth * devicePixelRatio) / header.width));
    });
    observer.observe(node);
    return () => {
      observer.disconnect();
      scheme.removeEventListener("change", readInk);
    };
  });

  /** The calm map, a pixel a cell: land dark and the sea faint. */
  const calm = $derived.by(() => {
    if (!frames || !ink) return undefined;
    const small = new OffscreenCanvas(header.width, header.height);
    const context = small.getContext("2d");
    if (!context) return undefined;
    context.fillStyle = ink;
    for (let index = 0; index < header.width * header.height; index++) {
      context.globalAlpha = frames.values[index] === header.nodata ? LAND_ALPHA : SEA_ALPHA;
      context.fillRect(index % header.width, Math.floor(index / header.width), 1, 1);
    }
    return small;
  });

  $effect(() => {
    const context = canvas?.getContext("2d");
    if (!canvas || !context || !frames || !calm || cell === 0) return;
    const { width, height } = header;
    const wave = new OffscreenCanvas(width, height);
    wave.getContext("2d")?.putImageData(new ImageData(paintSea(frames, frame), width, height), 0, 0);

    // Setting the size also clears the canvas.
    canvas.width = width * cell;
    canvas.height = height * cell;
    context.imageSmoothingEnabled = false;
    context.drawImage(calm, 0, 0, canvas.width, canvas.height);
    context.drawImage(wave, 0, 0, canvas.width, canvas.height);
    const gap = Math.max(1, Math.round(cell * GAP));
    for (let column = 0; column < width; column++) context.clearRect(column * cell, 0, gap, canvas.height);
    for (let row = 0; row < height; row++) context.clearRect(0, row * cell, canvas.width, gap);
  });

  /** The ports stand too close to be targets of their own, so a click takes the nearest one. */
  function pick(event: MouseEvent) {
    if (!map) return;
    const box = map.getBoundingClientRect();
    const away = ({ x, y }: { x: number; y: number }) =>
      Math.hypot(box.left + x * box.width - event.clientX, box.top + y * box.height - event.clientY);
    onpick(marks.reduce((near, mark) => (away(mark) < away(near) ? mark : near)).name);
  }
</script>

<!-- The list beside the map picks the same ports from the keyboard. -->
<!-- svelte-ignore a11y_click_events_have_key_events -->
<div
  bind:this={map}
  class="map"
  style:aspect-ratio="{header.width} / {header.height}"
  aria-hidden="true"
  onclick={pick}
>
  <canvas bind:this={canvas}></canvas>
  <span class="source" style:left="{source.x * 100}%" style:top="{source.y * 100}%"></span>
  {#each marks as mark (mark.name)}
    <span
      class="port"
      class:chosen={mark.name === port.name}
      style:left="{mark.x * 100}%"
      style:top="{mark.y * 100}%"
    ></span>
  {/each}
  <span class="name t-label-md" style:left="{chosen.x * 100}%" style:top="{chosen.y * 100}%">{port.name}</span>
</div>

<style>
  .map {
    position: relative;
    width: 100%;
    cursor: pointer;
    user-select: none;
  }

  canvas {
    display: block;
    width: 100%;
    height: 100%;
  }

  .source,
  .port,
  .name {
    position: absolute;
    pointer-events: none;
  }

  .source {
    width: 22px;
    height: 22px;
    margin: -11px;
    border: 2px solid var(--ink);
    border-radius: 50%;
  }

  .port {
    width: 7px;
    height: 7px;
    margin: -3.5px;
    border-radius: 2px;
    background: var(--surface);
    box-shadow: 0 0 0 1.5px var(--ink-alpha-72);
  }

  .port.chosen {
    background: var(--tide-100);
    box-shadow: 0 0 0 2px var(--ink);
  }

  .name {
    margin: -12px 0 0 14px;
    padding: 2px 6px;
    border-radius: 6px;
    background: var(--surface);
    box-shadow: var(--float-shadow);
    white-space: nowrap;
  }
</style>
