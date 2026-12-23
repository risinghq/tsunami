<script lang="ts">
  import { faultOf, upliftAt } from "#lib/fault.js";
  import { formatHeight } from "#lib/format.js";
  import { CREST, TROUGH } from "#lib/replay.js";
  import { chartAmplitude } from "#lib/station-records.js";

  let magnitude = $state(8);
  let depth = $state(39);
  let dip = $state(20);

  const id = $props.id();
  /** Km to each side of the fault's centre, and km under the sea floor. */
  const SIDE = 200;
  const DEEP = 150;
  const RISE = 100;

  // The fault rises to the left, toward the trench, as it does off Peru.
  const across = Array.from({ length: 201 }, (_, index) => index * 2 - SIDE);

  const fault = $derived(faultOf(magnitude, depth, dip));
  const uplift = $derived(across.map((x) => upliftAt(fault, -x)));
  const bound = $derived(chartAmplitude(uplift));
  const rise = $derived(Math.max(...uplift));
  const fall = $derived(Math.max(0, -Math.min(...uplift)));

  const toY = (metres: number) => (RISE / 2) * (1 - metres / bound);
  const line = $derived(across.map((x, index) => `${x} ${toY(uplift[index]).toFixed(2)}`).join("L"));
  const area = (side: (metres: number) => number) =>
    `M${-SIDE} ${RISE / 2}L${across.map((x, index) => `${x} ${toY(side(uplift[index])).toFixed(2)}`).join("L")}L${SIDE} ${RISE / 2}Z`;

  const controls = $derived([
    {
      key: "magnitude",
      label: "Magnitud",
      text: `${magnitude.toFixed(1)} Mw`,
      min: 6.5,
      max: 9.5,
      step: 0.1,
      value: magnitude,
      set: (value: number) => (magnitude = value),
    },
    {
      key: "depth",
      label: "Profundidad",
      text: `${depth} km`,
      min: 5,
      max: 60,
      step: 1,
      value: depth,
      set: (value: number) => (depth = value),
    },
    {
      key: "dip",
      label: "Buzamiento",
      text: `${dip}°`,
      min: 5,
      max: 45,
      step: 1,
      value: dip,
      set: (value: number) => (dip = value),
    },
  ]);

  const facts = $derived([
    ["Largo", `${fault.length.toFixed(0)} km`],
    ["Ancho", `${fault.width.toFixed(0)} km`],
    ["Deslizamiento", `${fault.slip.toFixed(2)} m`],
    ["El fondo sube", formatHeight(rise)],
    ["El fondo baja", formatHeight(fall)],
  ]);
</script>

<figure>
  <div class="controls">
    {#each controls as control (control.key)}
      <div>
        <div class="line t-label-md">
          <label for="{id}-{control.key}">{control.label}</label>
          <output for="{id}-{control.key}" class="num">{control.text}</output>
        </div>
        <input
          id="{id}-{control.key}"
          type="range"
          min={control.min}
          max={control.max}
          step={control.step}
          value={control.value}
          oninput={(event) => control.set(event.currentTarget.valueAsNumber)}
        />
      </div>
    {/each}
  </div>

  <div class="section" role="img" aria-label="Corte de la falla y del fondo del mar que levanta">
    <div class="floor">
      <svg viewBox="{-SIDE} 0 {SIDE * 2} {RISE}" preserveAspectRatio="none">
        <path d={area((metres) => Math.max(0, metres))} fill="rgb({CREST.join(' ')} / 0.35)" />
        <path d={area((metres) => Math.min(0, metres))} fill="rgb({TROUGH.join(' ')} / 0.35)" />
        <line x1={-SIDE} x2={SIDE} y1={RISE / 2} y2={RISE / 2} class="rest" />
        <path d="M{line}" class="trace" />
      </svg>
      <span class="t-body-sm num top">+{formatHeight(bound)}</span>
      <span class="t-body-sm num low">−{formatHeight(bound)}</span>
    </div>
    <div class="ground">
      <svg viewBox="{-SIDE} 0 {SIDE * 2} {DEEP}">
        <g transform="translate(0 {fault.depth}) rotate({fault.dip})">
          <line x1={-fault.width / 2} x2={fault.width / 2} y1="0" y2="0" class="fault" />
          <path d="M10 -11H-10M-5 -15L-10 -11L-5 -7" class="slip" />
          <path d="M-10 11H10M5 7L10 11L5 15" class="slip" />
        </g>
      </svg>
      <span class="t-body-sm top">Fondo del mar</span>
      <span class="t-body-sm num low">−{DEEP} km</span>
      <span class="t-body-sm num low end">{SIDE * 2} km de ancho</span>
    </div>
  </div>

  <dl class="facts">
    {#each facts as [label, value] (label)}
      <div>
        <dt class="t-body-sm">{label}</dt>
        <dd class="t-label-md num">{value}</dd>
      </div>
    {/each}
  </dl>

  <figcaption class="t-body-sm">
    Corte por el centro de la falla, a escala; arriba, el movimiento del fondo, ampliado. Si la falla no cabe bajo el
    fondo, el modelo la baja hasta dejar su borde superior a 1 km.
  </figcaption>
</figure>

<style>
  figure {
    margin: 24px 0;
    padding: 20px;
    border: 1px solid var(--border-faint);
    border-radius: 12px;
    background: var(--surface);
  }

  .controls {
    display: grid;
    gap: 8px 24px;
  }

  .line {
    display: flex;
    justify-content: space-between;
    gap: 12px;
  }

  input {
    width: 100%;
    height: 32px;
    accent-color: var(--tide-100);
  }

  /* 44px to the finger, 32px in the layout. */
  @media (pointer: coarse) {
    input {
      height: 44px;
      margin-block: -6px;
    }
  }

  .section {
    margin-top: 16px;
  }

  .floor,
  .ground {
    position: relative;
  }

  .ground {
    border-top: 1px solid var(--ink-alpha-48);
    border-radius: 0 0 8px 8px;
    background: var(--ink-alpha-4);
  }

  svg {
    display: block;
    width: 100%;
  }

  .floor svg {
    height: 112px;
  }

  svg * {
    vector-effect: non-scaling-stroke;
  }

  .rest {
    stroke: var(--ink-alpha-32);
    stroke-dasharray: 3 4;
  }

  .trace,
  .slip {
    fill: none;
    stroke: var(--ink);
    stroke-width: 1.5;
  }

  .fault {
    stroke: var(--tide-100);
    stroke-linecap: round;
    stroke-width: 4;
  }

  .section span {
    position: absolute;
    left: 8px;
    color: var(--ink-alpha-64);
    pointer-events: none;
  }

  .section .top {
    top: 4px;
  }

  .section .low {
    bottom: 4px;
  }

  .section .end {
    right: 8px;
    left: auto;
  }

  .facts {
    display: grid;
    grid-template-columns: repeat(2, 1fr);
    gap: 12px 16px;
    margin-top: 20px;
  }

  dt,
  figcaption {
    color: var(--ink-alpha-64);
  }

  figcaption {
    margin-top: 16px;
    text-wrap: pretty;
  }

  @media (min-width: 640px) {
    .controls {
      grid-template-columns: repeat(3, 1fr);
    }

    .facts {
      grid-template-columns: repeat(5, auto);
      justify-content: space-between;
    }
  }
</style>
