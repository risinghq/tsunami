<script lang="ts">
  import { formatDuration } from "#lib/arrivals.js";
  import { formatHeight } from "#lib/format.js";
  import { highest, type ReplayPort } from "#lib/replay.js";
  import { chartAmplitude, seriesPath } from "#lib/station-records.js";

  let {
    time,
    ports,
    port,
    second,
    onpick,
  }: {
    time: number[];
    ports: ReplayPort[];
    /** The chosen port. */
    port: ReplayPort;
    /** The replay's moment, in seconds after the earthquake. */
    second: number;
    onpick: (name: string) => void;
  } = $props();

  const id = $props.id();
  const WIDTH = 600;
  const HEIGHT = 180;

  const duration = $derived(time.at(-1) ?? 1);
  const amplitude = $derived(chartAmplitude(port.series));
  const path = $derived(seriesPath(time, port.series, { width: WIDTH, height: HEIGHT, duration, amplitude }));
  const hours = $derived(Array.from({ length: Math.floor(duration / 3600) }, (_, i) => i + 1));
  const crest = $derived(highest(time, port.series));
  const level = $derived(port.series[time.findIndex((each) => each >= second)] ?? 0);
</script>

<div class="head">
  <label for="{id}-port" class="t-label-md">Nivel del mar en</label>
  <select id="{id}-port" class="t-label-md" bind:value={() => port.name, onpick}>
    {#each ports as { name } (name)}<option value={name}>{name}</option>{/each}
  </select>
  <span class="t-label-md num level">{level < 0 ? "−" : "+"}{formatHeight(Math.abs(level))}</span>
</div>

<div class="chart">
  <svg viewBox="0 0 {WIDTH} {HEIGHT}" preserveAspectRatio="none" role="img" aria-label="Nivel del mar en {port.name}">
    <line x1="0" x2={WIDTH} y1={HEIGHT / 2} y2={HEIGHT / 2} class="axis" />
    {#each hours as hour (hour)}
      {@const x = (hour * 3600 * WIDTH) / duration}
      <line x1={x} x2={x} y1="0" y2={HEIGHT} class="tick" />
    {/each}
    <path d={path} class="trace" />
  </svg>
  <div class="playhead" style:left="{(second / duration) * 100}%"></div>
  <span class="t-body-sm muted num bound">+{formatHeight(amplitude)}</span>
  <span class="t-body-sm muted num bound low">−{formatHeight(amplitude)}</span>
</div>
<div class="hours t-body-sm muted num" aria-hidden="true">
  {#each [0, ...hours] as hour (hour)}
    <span style:left="{((hour * 3600) / duration) * 100}%">{hour} h</span>
  {/each}
</div>

<dl class="facts">
  <div>
    <dt class="t-body-sm muted">El mar cambia 1 cm</dt>
    <dd class="t-h5 num">{port.arrival === null ? "No llega" : formatDuration(port.arrival / 60)}</dd>
    <dd class="t-body-sm muted">después del sismo</dd>
  </div>
  <div>
    <dt class="t-body-sm muted">Nivel más alto</dt>
    <dd class="t-h5 num">{formatHeight(crest.metres)}</dd>
    <dd class="t-body-sm muted num">{formatDuration(crest.second / 60)} después</dd>
  </div>
</dl>
<p class="t-body-sm muted note">
  La estimación del inicio mide el viaje desde el epicentro. Aquí la ola sale de toda la falla y se cuenta desde 1 cm,
  por eso suele llegar antes.
</p>

<style>
  .muted {
    color: var(--ink-alpha-64);
  }

  .num {
    font-variant-numeric: tabular-nums;
  }

  .head {
    display: flex;
    align-items: center;
    gap: 8px;
    margin-bottom: 16px;
    white-space: nowrap;
  }

  select {
    min-height: 44px;
    min-width: 0;
    padding-inline: 12px;
    border-radius: 8px;
    background: var(--ink-alpha-4);
  }

  .level {
    margin-left: auto;
    color: var(--tide-ink);
  }

  .chart {
    position: relative;
  }

  svg {
    display: block;
    width: 100%;
    height: 200px;
    border-radius: 8px;
    background: var(--ink-alpha-2);
  }

  svg * {
    vector-effect: non-scaling-stroke;
  }

  .axis {
    stroke: var(--ink-alpha-48);
  }

  .tick {
    stroke: var(--ink-alpha-7);
  }

  .trace {
    fill: none;
    stroke: var(--tide-100);
    stroke-width: 1.5;
  }

  .playhead {
    position: absolute;
    top: 0;
    bottom: 0;
    width: 2px;
    margin-left: -1px;
    background: var(--ink);
  }

  .bound {
    position: absolute;
    top: 4px;
    left: 8px;
  }

  .bound.low {
    top: auto;
    bottom: 4px;
  }

  .hours {
    position: relative;
    height: 20px;
    margin-top: 4px;
  }

  .hours span {
    position: absolute;
    transform: translateX(-50%);
  }

  .hours span:first-child {
    transform: none;
  }

  .facts {
    display: grid;
    grid-template-columns: 1fr 1fr;
    gap: 16px;
    margin-top: 24px;
  }

  .note {
    margin-top: 16px;
    text-wrap: pretty;
  }
</style>
