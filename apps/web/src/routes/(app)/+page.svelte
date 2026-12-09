<script lang="ts">
  import AsciiSwell from "#lib/components/AsciiSwell.svelte";
  import BuoyBars from "#lib/components/BuoyBars.svelte";
  import { type Preset } from "#lib/components/EstimateTool.svelte";
  import Hero from "#lib/components/Hero.svelte";
  import SectionLabel from "#lib/components/SectionLabel.svelte";
  import ArrowIcon from "#lib/components/ui/ArrowIcon.svelte";
  import Button from "#lib/components/ui/Button.svelte";
  import { formatCoordinates, formatMagnitude, formatWhen } from "#lib/format.js";
  import { EVENTS_DOC_URL, REPO_URL } from "#lib/links.js";

  let { data } = $props();
  const COMMAND = "uv run tsdhn calc --mw 8.0 --lat -13.39 --lon -76.60";

  // The catalogue epicentres of the four events docs/events.md checks against the sea.
  const WORKED: Preset[] = [
    {
      label: "Pisco 2007",
      detail: "Mw 8.0",
      note: "Frente a Ica, Perú. 15 ago 2007, 39 km.",
      values: { magnitude: 8.0, depth: 39, latitude: -13.386, longitude: -76.603, datetime: "2007-08-15T23:40" },
    },
    {
      label: "Maule 2010",
      detail: "Mw 8.8",
      note: "Frente a Maule, Chile. 27 feb 2010, 23 km.",
      values: { magnitude: 8.8, depth: 23, latitude: -36.122, longitude: -72.898, datetime: "2010-02-27T06:34" },
    },
    {
      label: "Iquique 2014",
      detail: "Mw 8.2",
      note: "Frente a Tarapacá, Chile. 1 abr 2014, 25 km.",
      values: { magnitude: 8.2, depth: 25, latitude: -19.6097, longitude: -70.7691, datetime: "2014-04-01T23:46" },
    },
    {
      label: "Illapel 2015",
      detail: "Mw 8.3",
      note: "Frente a Coquimbo, Chile. 16 set 2015, 22 km.",
      values: { magnitude: 8.3, depth: 22, latitude: -31.5729, longitude: -71.6744, datetime: "2015-09-16T22:54" },
    },
  ];

  const presets = $derived<Preset[]>(
    data.reportPreset
      ? [
          ...WORKED,
          {
            label: "Último reporte IGP",
            detail: `M ${formatMagnitude(data.reportPreset.values.magnitude)}`,
            note: `Reporte n.º ${data.reportPreset.number} del IGP, ${data.reportPreset.values.depth} km.`,
            values: data.reportPreset.values,
          },
        ]
      : WORKED,
  );

  // docs/events.md, Results: the single fault the app runs, ETOPO 2022 at 1′.
  const buoys = [
    { event: "Pisco 2007", buoy: "DART 32401", record: 8, model: 3, r: 0.59 },
    { event: "Maule 2010", buoy: "DART 32412", record: 25, model: 15, r: 0.75 },
    { event: "Iquique 2014", buoy: "DART 32401", record: 25, model: 36, r: 0.75 },
    { event: "Iquique 2014", buoy: "DART 32402", record: 4, model: 6, r: 0.48 },
    { event: "Illapel 2015", buoy: "DART 32402", record: 13, model: 11, r: 0.55 },
  ];

  const outputs = [
    { title: "Hora de llegada", body: "17 puertos, en UTC." },
    { title: "Mapa de altura", body: "La ola máxima sobre el Pacífico." },
    { title: "Mareogramas", body: "Nivel del mar, minuto a minuto." },
    { title: "Informe DHN", body: "Los PDF del procedimiento oficial." },
  ];

  const limits = [
    { value: "6.5–9.5", label: "Magnitud Mw" },
    { value: "0–700 km", label: "Profundidad" },
    { value: "60°S–61°N", label: "Epicentro" },
    { value: "17", label: "Puertos" },
  ];

  let copied = $state(false);
  async function copyCommand() {
    await navigator.clipboard.writeText(COMMAND);
    copied = true;
    setTimeout(() => (copied = false), 1500);
  }
</script>

<svelte:head>
  <title>Tsunami · Hora de llegada a cada puerto</title>
  <meta
    name="description"
    content="Elija un sismo del Pacífico y vea cuándo llega la primera ola a 17 puertos, de La Cruz a Arica. Gratis y sin cuenta."
  />
</svelte:head>

<Hero {presets} latest={data.recentQuakes?.[0]} />

<section aria-labelledby="live-title">
  <SectionLabel index={1} total={5} spaced title="En vivo" id="live-title" />
  <div class="intro gutter">
    <h3 class="t-h2">Reportes del IGP y <span class="accent">pronósticos automáticos</span></h3>
    <p class="t-body-lg muted">Cada sismo M7+ en el mar lanza una simulación.</p>
  </div>
  <div class="grid two">
    <div class="cell">
      <p class="t-mono-xs label">Reportes IGP</p>
      {#if data.recentQuakes === null}
        <p class="t-body-md muted">No disponibles por ahora.</p>
      {:else if data.recentQuakes.length === 0}
        <p class="t-body-md muted">Aún no hay reportes.</p>
      {:else}
        <ul class="rows">
          {#each data.recentQuakes as quake (quake.number)}
            <li>
              <a href="/quakes/{quake.number}" class="row">
                <span class="t-label-md num">M {formatMagnitude(quake.magnitude)}</span>
                <span class="t-body-sm muted num grow">{formatCoordinates(quake.lat, quake.lon)}</span>
                <time class="t-body-sm muted" datetime={quake.origin}>{formatWhen(new Date(quake.origin))}</time>
              </a>
            </li>
          {/each}
        </ul>
      {/if}
      <a href="/quakes" class="t-label-md more">Todos los sismos <ArrowIcon /></a>
    </div>
    <div class="cell">
      <p class="t-mono-xs label">Pronóstico automático</p>
      {#if data.latestForecast === null}
        <p class="t-body-md muted">No disponible por ahora.</p>
      {:else if data.latestForecast.length === 0}
        <p class="t-body-md muted">Ninguno en curso. Se lanza con cada sismo M7+ en el mar.</p>
      {:else}
        {@const forecast = data.latestForecast[0]}
        <ul class="rows">
          <li>
            <a href="/forecasts/{forecast.event}" class="row">
              <span class="t-label-md num">M {formatMagnitude(forecast.magnitude)}</span>
              <span class="t-body-sm muted grow">{forecast.place}</span>
              <time class="t-body-sm muted" datetime={forecast.origin}>{formatWhen(new Date(forecast.origin))}</time>
            </a>
          </li>
        </ul>
      {/if}
      <a href="/forecasts" class="t-label-md more">Los pronósticos <ArrowIcon /></a>
    </div>
  </div>
</section>

<section aria-labelledby="sea-title">
  <SectionLabel index={2} total={5} spaced title="Validación" id="sea-title" />
  <div class="intro gutter">
    <h3 class="t-h2">Comparado con <span class="accent">cinco boyas DART</span></h3>
    <p class="t-body-lg muted">Altura máxima medida y simulada, en cm, para cuatro sismos.</p>
  </div>
  <div class="table-wrap gutter">
    <BuoyBars rows={buoys} />
    <p class="t-body-sm muted footnote">
      Falla única, batimetría ETOPO 2022 a 1′. Detalle en <a href={EVENTS_DOC_URL}>docs/events.md</a>.
    </p>
  </div>
</section>

<section aria-labelledby="outputs-title">
  <SectionLabel index={3} total={5} spaced title="Resultados" id="outputs-title" />
  <div class="intro gutter">
    <h3 class="t-h2">Qué entrega <span class="accent">una simulación</span></h3>
  </div>
  <ul class="grid four">
    {#each outputs as output, index (output.title)}
      <li class="cell output">
        <span class="t-mono-xs label">{String(index + 1).padStart(2, "0")}</span>
        <h4 class="t-h5">{output.title}</h4>
        <p class="t-body-md muted">{output.body}</p>
      </li>
    {/each}
  </ul>
</section>

<section aria-labelledby="open-title">
  <SectionLabel index={4} total={5} spaced title="Código abierto" id="open-title" />
  <div class="intro gutter">
    <h3 class="t-h2">Código abierto, <span class="accent">licencia MIT</span></h3>
    <p class="t-body-lg muted">El mismo cálculo corre en la terminal.</p>
  </div>
  <div class="gutter open">
    <div class="command">
      <code class="t-mono-sm"><span class="prompt" aria-hidden="true">$</span> {COMMAND}</code>
      <button type="button" class="t-label-xs copy" onclick={copyCommand}>
        {copied ? "Copiado ✓" : "Copiar"}
      </button>
    </div>
    <a href={REPO_URL} class="t-label-md more">risinghq/tsunami <ArrowIcon /></a>
  </div>
</section>

<section aria-labelledby="limits-title">
  <SectionLabel index={5} total={5} spaced title="Límites" id="limits-title" />
  <div class="intro gutter">
    <h3 class="t-h2">Rango <span class="accent">del modelo</span></h3>
    <p class="t-body-lg muted">No es una alerta oficial. Las alertas las emite la DHN.</p>
  </div>
  <dl class="grid four">
    {#each limits as limit (limit.label)}
      <div class="cell">
        <dt class="t-mono-xs label">{limit.label}</dt>
        <dd class="t-h3 num">{limit.value}</dd>
      </div>
    {/each}
  </dl>
</section>

<section class="band closing" aria-labelledby="closing-title">
  <div class="closing-swell" aria-hidden="true">
    <AsciiSwell columns={200} rows={22} />
  </div>
  <div class="gutter closing-text">
    <h2 id="closing-title" class="t-h2">Tiempos de llegada <span class="accent">por puerto</span></h2>
    <div class="ctas">
      <Button href="#hero-title">Calcular la llegada</Button>
      <Button href="/signup" variant="tertiary">Crear cuenta</Button>
    </div>
  </div>
</section>

<style>
  .label {
    color: var(--tide-ink);
    text-transform: uppercase;
  }

  h2,
  h3 {
    text-wrap: balance;
  }

  .accent {
    color: var(--tide-ink);
  }

  .muted {
    color: var(--ink-alpha-64);
  }

  /* Each section opens on a centred headline with open sea above and below it. */
  .intro {
    display: flex;
    flex-direction: column;
    align-items: center;
    gap: 16px;
    padding-block: 72px 56px;
    text-align: center;
  }

  .intro h3 {
    max-width: 20ch;
  }

  .intro p {
    max-width: 640px;
  }

  .grid {
    display: grid;
    border-top: 1px solid var(--border-faint);
  }

  .cell {
    display: flex;
    flex-direction: column;
    gap: 8px;
    padding: 28px 16px 32px;
  }

  .cell + .cell {
    border-top: 1px solid var(--border-faint);
  }

  .rows {
    display: flex;
    flex-direction: column;
  }

  .row {
    display: flex;
    min-height: 44px;
    align-items: center;
    gap: 12px;
    border-bottom: 1px solid var(--border-faint);
    transition: padding 0.25s var(--ease-disclosure);
  }

  .row:hover {
    padding-left: 4px;
  }

  .row:hover .t-label-md {
    color: var(--tide-ink);
  }

  .grow {
    min-width: 0;
    flex: 1;
    overflow: hidden;
    text-overflow: ellipsis;
    white-space: nowrap;
  }

  .more {
    display: inline-flex;
    min-height: 44px;
    align-items: center;
    gap: 6px;
    color: var(--tide-ink);
  }

  .more :global(svg) {
    transition: transform 0.3s var(--ease-disclosure);
  }

  .more:hover :global(svg) {
    transform: translateX(3px);
  }

  .table-wrap {
    overflow-x: auto;
    padding-bottom: 64px;
  }

  .footnote {
    margin-top: 16px;
  }

  .footnote a {
    color: var(--tide-ink);
  }

  .footnote a:hover {
    text-decoration: underline;
  }

  /* An output cell lights up like a tab: tint and a rule that grows along its top. */
  .output {
    position: relative;
    justify-content: flex-end;
    transition: background-color 0.25s var(--ease-panel);
  }

  /* Tall cells only where they stand side by side; stacked, height is waste. */
  @media (min-width: 640px) {
    .output {
      min-height: 200px;
    }
  }

  .output::before {
    position: absolute;
    inset: -1px 0 auto;
    height: 2px;
    background: var(--tide-100);
    content: "";
    transform: scaleX(0);
    transform-origin: left;
    transition: transform 0.45s var(--ease-disclosure);
  }

  .output:hover {
    background: var(--tide-6);
  }

  .output:hover::before {
    transform: none;
  }

  .output .label {
    margin-bottom: auto;
  }

  .open {
    display: flex;
    flex-direction: column;
    align-items: center;
    gap: 16px;
    padding-bottom: 80px;
  }

  .command {
    display: flex;
    max-width: 100%;
    align-items: center;
    gap: 16px;
    padding: 12px 12px 12px 16px;
    border-radius: 12px;
    background: var(--surface);
    box-shadow: var(--card-shadow);
  }

  .command code {
    overflow-x: auto;
    white-space: nowrap;
  }

  .prompt {
    color: var(--tide-ink);
    user-select: none;
  }

  .copy {
    flex: none;
    min-width: 72px;
    min-height: 32px;
    padding: 0 10px;
    border: 1px solid var(--border-faint);
    border-radius: 8px;
    transition:
      border-color 0.15s,
      transform 0.15s var(--ease-disclosure);
  }

  .copy:hover {
    border-color: var(--ink-alpha-48);
  }

  .copy:active {
    transform: scale(0.96);
  }

  dd {
    order: -1;
  }

  .closing {
    position: relative;
    overflow: hidden;
  }

  .closing-swell {
    position: absolute;
    bottom: 0;
    left: 50%;
    opacity: 0.4;
    transform: translateX(-50%);
    mask-image: linear-gradient(to right, transparent, black 30%, black 70%, transparent);
  }

  .closing-text {
    position: relative;
    display: flex;
    flex-direction: column;
    align-items: center;
    gap: 24px;
    padding-block: 80px 120px;
    text-align: center;
  }

  .ctas {
    display: flex;
    flex-wrap: wrap;
    justify-content: center;
    gap: 12px;
  }

  @media (min-width: 640px) {
    .cell {
      padding-inline: 32px;
    }
  }

  @media (min-width: 768px) {
    .two {
      grid-template-columns: repeat(2, 1fr);
    }

    .four {
      grid-template-columns: repeat(4, 1fr);
    }

    .cell + .cell {
      border-top: 0;
      border-left: 1px solid var(--border-faint);
    }
  }

  @media (min-width: 996px) {
    .intro {
      padding-block: 112px 80px;
    }
  }
</style>
