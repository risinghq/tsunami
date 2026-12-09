<script lang="ts" module>
  export type OutputKind = "arrivals" | "height" | "gauge" | "report";
</script>

<script lang="ts">
  let { kind }: { kind: OutputKind } = $props();

  // Minutes after the 23:40:57 origin, from the Pisco 2007 run in cli-run.txt.
  const arrivals = [
    { port: "Cerro Azul", time: "23:53", minutes: 12 },
    { port: "Pisco", time: "00:05", minutes: 24 },
    { port: "Callao", time: "00:30", minutes: 49 },
    { port: "Arica", time: "00:59", minutes: 78 },
  ];
  const LONGEST = 78;

  // A drawn height field: the energy leaves the fault as a beam across the
  // ocean, strongest at the source. It illustrates the map; it is not a run.
  const COLUMNS = 28;
  const ROWS = 14;
  const cells = Array.from({ length: COLUMNS * ROWS }, (_, index) => {
    const x = (index % COLUMNS) / (COLUMNS - 1);
    const y = Math.floor(index / COLUMNS) / (ROWS - 1);
    const source = Math.exp(-((x - 0.78) ** 2) / 0.004 - ((y - 0.5) ** 2) / 0.02);
    const beam = Math.exp(-((y - 0.5 + (0.78 - x) * 0.15) ** 2) / 0.012) * Math.max(0, 0.78 - x) * 0.9;
    const coast = x > 0.86 ? 0 : 1;
    return { x: index % COLUMNS, y: Math.floor(index / COLUMNS), level: coast * Math.min(1, source + beam) };
  });

  // A drawn gauge record: flat sea, the first wave, then a decaying ring.
  const gauge = Array.from({ length: 121 }, (_, step) => {
    const t = step / 120;
    const after = t - 0.22;
    const height = after < 0 ? 0 : Math.sin(after * 38) * Math.exp(-after * 3.2) * (1 - Math.exp(-after * 40));
    return `${(t * 240).toFixed(1)},${(48 - height * 36).toFixed(1)}`;
  }).join(" ");
</script>

{#if kind === "arrivals"}
  <figure class="figure" aria-label="Hora de llegada en cuatro puertos, Pisco 2007">
    <ol class="arrivals">
      {#each arrivals as arrival (arrival.port)}
        <li>
          <span class="t-body-sm port">{arrival.port}</span>
          <span class="bar" style:--span={arrival.minutes / LONGEST}></span>
          <span class="t-mono-xs num">{arrival.time}</span>
        </li>
      {/each}
    </ol>
    <figcaption class="t-mono-xs caption">Pisco 2007 · UTC</figcaption>
  </figure>
{:else if kind === "height"}
  <figure class="figure" aria-label="Ilustración de un mapa de altura máxima">
    <svg viewBox="0 0 {COLUMNS * 8} {ROWS * 8}" class="heat" aria-hidden="true">
      {#each cells as cell (`${cell.x}-${cell.y}`)}
        <rect
          x={cell.x * 8 + 0.5}
          y={cell.y * 8 + 0.5}
          width="7"
          height="7"
          rx="1"
          class:land={cell.x / (COLUMNS - 1) > 0.86}
          style:--level={cell.level}
        />
      {/each}
    </svg>
    <figcaption class="t-mono-xs caption">Ilustración · m</figcaption>
  </figure>
{:else if kind === "gauge"}
  <figure class="figure" aria-label="Ilustración de un mareograma">
    <svg viewBox="0 0 240 96" class="gauge" aria-hidden="true">
      <line x1="0" y1="48" x2="240" y2="48" class="zero" />
      <line x1="52.8" y1="4" x2="52.8" y2="92" class="arrival" />
      <polyline points={gauge} class="trace" />
    </svg>
    <figcaption class="t-mono-xs caption">Ilustración · nivel del mar</figcaption>
  </figure>
{:else}
  <figure class="figure" aria-label="Página de un informe en PDF">
    <div class="sheets" aria-hidden="true">
      <div class="sheet back"></div>
      <div class="sheet">
        <span class="line wide"></span>
        <span class="line"></span>
        <span class="map"></span>
        <span class="line"></span>
        <span class="line short"></span>
      </div>
    </div>
    <figcaption class="t-mono-xs caption">maxola.pdf · ttt.pdf</figcaption>
  </figure>
{/if}

<style>
  .figure {
    display: flex;
    height: 168px;
    flex-direction: column;
    justify-content: space-between;
    gap: 12px;
    margin: 0 0 24px;
  }

  .caption {
    color: var(--ink-alpha-48);
    text-transform: uppercase;
  }

  .arrivals {
    display: flex;
    flex-direction: column;
    gap: 10px;
    padding-top: 8px;
  }

  .arrivals li {
    display: grid;
    grid-template-columns: 72px 1fr auto;
    align-items: center;
    gap: 10px;
  }

  .port {
    color: var(--ink-alpha-72);
  }

  .bar {
    height: 6px;
    border-radius: 3px;
    background: linear-gradient(to right, var(--tide-100), var(--tide-100)) no-repeat left / calc(var(--span) * 100%)
      100%;
    background-color: var(--tide-12);
  }

  .num {
    color: var(--tide-ink);
    font-variant-numeric: tabular-nums;
  }

  .heat,
  .gauge {
    width: 100%;
    height: 120px;
  }

  .heat rect {
    fill: var(--tide-100);
    fill-opacity: calc(0.06 + var(--level) * 0.94);
  }

  .heat rect.land {
    fill: var(--ink-alpha-7);
    fill-opacity: 1;
  }

  .gauge .zero {
    stroke: var(--border-faint);
  }

  .gauge .arrival {
    stroke: var(--tide-24);
    stroke-dasharray: 3 3;
  }

  .gauge .trace {
    fill: none;
    stroke: var(--tide-100);
    stroke-width: 1.5;
    stroke-linejoin: round;
  }

  .sheets {
    position: relative;
    height: 128px;
  }

  .sheet {
    position: absolute;
    top: 0;
    left: 12px;
    display: flex;
    width: 96px;
    height: 124px;
    flex-direction: column;
    gap: 7px;
    padding: 12px 10px;
    border: 1px solid var(--border-faint);
    border-radius: 4px;
    background: var(--surface);
    box-shadow: var(--card-shadow);
  }

  .sheet.back {
    left: 28px;
    top: 4px;
    transform: rotate(5deg);
  }

  .line {
    height: 4px;
    border-radius: 2px;
    background: var(--ink-alpha-7);
  }

  .line.wide {
    width: 70%;
    background: var(--tide-24);
  }

  .line.short {
    width: 50%;
  }

  .map {
    flex: 1;
    border-radius: 2px;
    background: radial-gradient(ellipse 40% 30% at 70% 50%, var(--tide-100), var(--tide-12) 70%, transparent);
  }
</style>
