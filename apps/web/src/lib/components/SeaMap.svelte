<script lang="ts">
  import { untrack } from "svelte";

  import { formatDuration, type PortArrival } from "#lib/arrivals.js";
  import { type Place, type SeaView, isLand, seaView, toPixels, toPlace } from "#lib/pacific.js";
  import { SeaGrid } from "#lib/sea-grid.js";
  import { STATIONS } from "#lib/stations.js";
  import { prefersReducedMotion, watchVisible } from "#lib/visible.js";

  let {
    epicentre,
    arrivals,
    frame,
    onpick,
  }: {
    epicentre: Place;
    /** The ports in order of arrival, or none while they are being calculated. */
    arrivals: PortArrival[];
    /** The parallels the map spans, and the meridian it holds at `x` pixels for a given width. */
    frame: (width: number) => { north: number; south: number; lon: number; x: number };
    onpick: (place: Place) => void;
  } = $props();

  /** The least height between two names, so each reads on its own. */
  const LABEL_SPACING = 28;
  /** How close to a port the pointer has to be to name it. */
  const REACH = 32;
  /** How close a click has to be to count as on the port. The sea past it still takes the epicentre. */
  const ON_PORT = 12;
  /** Room for the epicentre's mark beside a name on the same line. */
  const MARK_CLEARANCE = 18;

  let map = $state<HTMLDivElement>();
  let canvas = $state<HTMLCanvasElement>();
  let grid = $state.raw<SeaGrid>();
  let view = $state.raw<SeaView>();
  /** How many ports the wave on screen has reached. */
  let reached = $state(0);
  let overSea = $state(false);
  /** The port under the pointer. */
  let pointed = $state<string>();

  const mark = $derived(view && toPixels(view, epicentre));
  const order = $derived(new Map(arrivals.map((arrival, index) => [arrival.port, { ...arrival, index }])));

  const ports = $derived.by(() => {
    const on = view;
    if (!on) return [];
    return STATIONS.map((station) => ({
      name: station.name,
      arrival: order.get(station.name),
      ...toPixels(on, station),
    }));
  });

  /** The pointed port, the first the wave reaches and the two ends of the coast, while their names have room. */
  const labels = $derived.by(() => {
    const placed: ((typeof ports)[number] & { start: number })[] = [];
    const coast = ports.filter(({ arrival }) => arrival).toSorted((a, b) => a.y - b.y);
    const wanted = [
      coast.find(({ name }) => name === pointed),
      coast.find(({ arrival }) => arrival?.index === 0),
      coast.at(0),
      coast.at(-1),
    ];
    for (const port of wanted) {
      if (port && placed.every(({ y }) => Math.abs(y - port.y) >= LABEL_SPACING)) {
        placed.push({ ...port, start: labelStart(port) });
      }
    }
    return placed;
  });

  /** Beside the port, or past the epicentre's mark when the mark would cover the name. */
  function labelStart({ x, y }: { x: number; y: number }) {
    const beside = x + 10;
    const covered = mark && Math.abs(mark.y - y) < MARK_CLEARANCE + 10 && mark.x > x - MARK_CLEARANCE;
    return covered && mark.x < x + 160 ? Math.max(beside, mark.x + MARK_CLEARANCE) : beside;
  }

  const showHour = (hours: number) => {
    reached = arrivals.filter(({ minutes }) => minutes <= hours * 60).length;
  };

  $effect(() => {
    const context = canvas?.getContext("2d");
    if (!canvas || !context) return;
    // The next effect moves the epicentre; this one must not run again for it.
    const sea = new SeaGrid(canvas, context, untrack(() => epicentre));
    grid = sea;
    const scheme = matchMedia("(prefers-color-scheme: dark)");
    const onScheme = () => {
      sea.readColors();
      if (reduced) sea.drawStill();
    };
    const reduced = prefersReducedMotion();
    scheme.addEventListener("change", onScheme);
    const node = canvas;
    const observer = new ResizeObserver(() => {
      view = seaView(node.clientHeight, frame(node.clientWidth));
      sea.resize(view);
      if (reduced) sea.drawStill();
      else sea.draw(sea.hours());
    });
    observer.observe(node);
    const unwatch = reduced
      ? () => {}
      : watchVisible(node, (visible) => (visible ? sea.play(showHour) : sea.pause()));
    return () => {
      unwatch();
      sea.pause();
      observer.disconnect();
      scheme.removeEventListener("change", onScheme);
    };
  });

  $effect(() => {
    if (!grid) return;
    grid.strike({ lat: epicentre.lat, lon: epicentre.lon });
    if (prefersReducedMotion()) showHour(grid.drawStill());
  });

  function placeAt(event: MouseEvent): Place | null {
    if (!map || !view) return null;
    const box = map.getBoundingClientRect();
    const place = toPlace(view, event.clientX - box.left, event.clientY - box.top);
    return isLand(place) ? null : place;
  }

  function portNear(event: MouseEvent, reach: number): string | undefined {
    if (!map) return undefined;
    const box = map.getBoundingClientRect();
    let nearest = reach;
    let found: string | undefined;
    for (const { name, x, y } of ports) {
      const distance = Math.hypot(event.clientX - box.left - x, event.clientY - box.top - y);
      if (distance < nearest) [nearest, found] = [distance, name];
    }
    return found;
  }

  function point(event: PointerEvent) {
    overSea = placeAt(event) !== null;
    // The mark sits over the ports nearest the earthquake, and pointing at it is not pointing at them.
    const onMark = (event.target as HTMLElement).classList.contains("mark");
    pointed = onMark ? undefined : portNear(event, REACH);
  }

  function pick(event: MouseEvent) {
    const place = placeAt(event);
    if (place) onpick(place);
  }

  /** A tap on a port asks for its time; it must not move the earthquake there. */
  function click(event: MouseEvent) {
    if (!portNear(event, ON_PORT)) pick(event);
  }

  function drag(event: PointerEvent) {
    const handle = event.currentTarget as HTMLElement;
    if (handle.hasPointerCapture(event.pointerId)) pick(event);
  }
</script>

<!-- The fields beside the map set the same epicentre from the keyboard, and the table gives the same times. -->
<!-- svelte-ignore a11y_click_events_have_key_events -->
<div
  bind:this={map}
  class="map"
  class:over-sea={overSea}
  aria-hidden="true"
  onclick={click}
  onpointerdown={point}
  onpointermove={point}
  onpointerleave={(event) => event.pointerType === "mouse" && (pointed = undefined)}
>
  <canvas bind:this={canvas}></canvas>
  {#each ports as port (port.name)}
    <span
      class="port"
      class:reached={port.arrival && port.arrival.index < reached}
      class:pointed={port.name === pointed}
      style:translate="{port.x}px {port.y}px"
    ></span>
  {/each}
  {#each labels as port (port.name)}
    <span
      class="label num {port.arrival?.index === 0 ? 't-label-md' : 't-body-sm'}"
      class:quiet={port.arrival?.index !== 0 && port.name !== pointed}
      style:translate="{port.start}px {port.y}px"
    >
      <span>{port.name}</span>
      {#if port.arrival}<span class="time">{formatDuration(port.arrival.minutes)}</span>{/if}
    </span>
  {/each}
  {#if mark}
    <span
      class="mark"
      role="presentation"
      style:translate="{mark.x}px {mark.y}px"
      onpointerdown={(event) => event.currentTarget.setPointerCapture(event.pointerId)}
      onpointermove={drag}
      onclick={(event) => event.stopPropagation()}
    ></span>
  {/if}
</div>

<style>
  .map {
    position: absolute;
    inset: 0;
    overflow: hidden;
    user-select: none;
  }

  .map.over-sea {
    cursor: crosshair;
  }

  canvas {
    display: block;
    width: 100%;
    height: 100%;
  }

  .port,
  .label,
  .mark {
    position: absolute;
    top: 0;
    left: 0;
  }

  .port {
    width: 7px;
    height: 7px;
    margin: -3.5px;
    border-radius: 2px;
    background: var(--surface);
    box-shadow: 0 0 0 1.5px var(--ink-alpha-72);
    pointer-events: none;
    transition:
      background-color 0.2s,
      box-shadow 0.2s,
      scale 0.15s var(--ease-disclosure);
  }

  .port.pointed {
    scale: 1.4;
  }

  .port.reached {
    background: var(--tide-100);
    box-shadow: 0 0 0 1.5px var(--tide-ink);
  }

  .label {
    display: flex;
    gap: 6px;
    margin-top: -12px;
    padding-inline: 6px;
    border-radius: 6px;
    background: color-mix(in srgb, var(--background-base) 88%, transparent);
    line-height: 24px;
    pointer-events: none;
    white-space: nowrap;
  }

  .time {
    color: var(--tide-ink);
  }

  .label.quiet,
  .quiet .time {
    color: var(--ink-alpha-64);
  }

  .mark {
    width: 44px;
    height: 44px;
    margin: -22px;
    border-radius: 50%;
    cursor: grab;
    touch-action: none;
  }

  .mark:active {
    cursor: grabbing;
  }

  .mark::before {
    position: absolute;
    inset: 13px;
    border: 3px solid var(--surface);
    border-radius: 50%;
    background: var(--danger);
    box-shadow: 0 0 0 1px var(--danger), 0 2px 8px #00000040;
    content: "";
    transition: scale 0.2s var(--ease-disclosure);
  }

  .mark:hover::before {
    scale: 1.2;
  }

  @media (prefers-reduced-motion: reduce) {
    .port,
    .mark::before {
      transition: none;
    }
  }
</style>
