<script lang="ts">
  import AsciiSwell from "#lib/components/AsciiSwell.svelte";
  import BuoyBars from "#lib/components/BuoyBars.svelte";
  import CliRun from "#lib/components/CliRun.svelte";
  import Hero from "#lib/components/Hero.svelte";
  import LiveStrip from "#lib/components/LiveStrip.svelte";
  import { type Preset } from "#lib/components/QuakeTabs.svelte";
  import RunReplay from "#lib/components/RunReplay.svelte";
  import SectionLabel from "#lib/components/SectionLabel.svelte";
  import SectionSpacer from "#lib/components/SectionSpacer.svelte";
  import ArrowIcon from "#lib/components/ui/ArrowIcon.svelte";
  import Button from "#lib/components/ui/Button.svelte";
  import { formatMagnitude } from "#lib/format.js";
  import { REPO_URL } from "#lib/links.js";

  let { data } = $props();

  // The catalogue epicentres of the four events docs/events.md checks against the sea.
  const WORKED: Preset[] = [
    {
      label: "Pisco 2007",
      detail: "Mw 8.0",
      note: "Frente a Ica, Perú. 15 ago 2007, 39 km.",
      values: { magnitude: 8.0, depth: 39, latitude: -13.386, longitude: -76.603, datetime: "2007-08-15T23:40", points: [] },
    },
    {
      label: "Maule 2010",
      detail: "Mw 8.8",
      note: "Frente a Maule, Chile. 27 feb 2010, 23 km.",
      values: { magnitude: 8.8, depth: 23, latitude: -36.122, longitude: -72.898, datetime: "2010-02-27T06:34", points: [] },
    },
    {
      label: "Iquique 2014",
      detail: "Mw 8.2",
      note: "Frente a Tarapacá, Chile. 1 abr 2014, 25 km.",
      values: { magnitude: 8.2, depth: 25, latitude: -19.6097, longitude: -70.7691, datetime: "2014-04-01T23:46", points: [] },
    },
    {
      label: "Illapel 2015",
      detail: "Mw 8.3",
      note: "Frente a Coquimbo, Chile. 16 set 2015, 22 km.",
      values: { magnitude: 8.3, depth: 22, latitude: -31.5729, longitude: -71.6744, datetime: "2015-09-16T22:54", points: [] },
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
    { title: "Hora de llegada", body: "A 17 puertos, en UTC." },
    { title: "Mapa de altura", body: "La ola más alta en cada punto del mar." },
    { title: "Mareogramas", body: "El nivel del mar, minuto a minuto." },
    { title: "Informes PDF", body: "Con el procedimiento de la DHN." },
  ];
</script>

<svelte:head>
  <title>Tsunami · Hora de llegada a cada puerto</title>
  <meta
    name="description"
    content="Hora de llegada de un tsunami y altura de la ola en 17 puertos del Perú, de La Cruz a Arica, calculadas a partir de los datos del sismo."
  />
</svelte:head>

<Hero {presets} latest={data.recentQuakes?.[0]} signedIn={data.user !== null} />

<LiveStrip quakes={data.recentQuakes ?? []} forecast={data.latestForecast?.[0]} />

<section aria-labelledby="run-title">
  <SectionLabel index={1} total={3} spaced title="Simulación" id="run-title" />
  <div class="intro gutter">
    <h3 class="t-h2">El tsunami de Pisco, <span class="accent">minuto a minuto</span></h3>
    <p class="t-body-lg muted">
      Una simulación real del sismo de 2007, Mw 8.0. Tsunami hace una igual para cada sismo de magnitud 6.5 o más en el
      mar.
    </p>
  </div>
  <div class="gutter run">
    <RunReplay />
  </div>
  <h4 class="t-label-md gutter outputs-title">Qué entrega cada simulación</h4>
  <dl class="outputs">
    {#each outputs as output (output.title)}
      <div class="output gutter">
        <dt class="t-label-md">{output.title}</dt>
        <dd class="t-body-md muted">{output.body}</dd>
      </div>
    {/each}
  </dl>
</section>

<section aria-labelledby="sea-title">
  <SectionLabel index={2} total={3} spaced title="Validación" id="sea-title" />
  <div class="intro gutter">
    <h3 class="t-h2">Comparado con <span class="accent">cinco boyas DART</span></h3>
    <p class="t-body-lg muted">Altura máxima medida y simulada, en cm, para cuatro sismos.</p>
  </div>
  <div class="table-wrap gutter">
    <BuoyBars rows={buoys} />
    <p class="t-body-sm muted footnote">
      Falla única, batimetría ETOPO 2022 a 1′.
      <a href="/docs/validacion#contra-las-boyas-dart">Cómo se hizo la comparación</a>
    </p>
  </div>
</section>

<section aria-labelledby="open-title">
  <SectionLabel index={3} total={3} spaced title="Código abierto" id="open-title" />
  <div class="intro gutter">
    <h3 class="t-h2">Código abierto, <span class="accent">licencia MIT</span></h3>
    <p class="t-body-lg muted">Haga la misma estimación en su terminal. Esta es la de Pisco 2007.</p>
  </div>
  <div class="gutter open">
    <CliRun />
    <a href={REPO_URL} class="t-label-md more">risinghq/tsunami <ArrowIcon /></a>
  </div>
</section>

<SectionSpacer />
<section class="band closing" aria-labelledby="closing-title">
  <div class="gutter closing-text">
    <h2 id="closing-title" class="t-h2">Simule un sismo <span class="accent">en minutos</span></h2>
    <p class="t-body-lg muted">Indique magnitud, profundidad y epicentro. La cuenta es gratuita.</p>
    <div class="ctas">
      {#if data.user}
        <Button href="/new">Nueva simulación</Button>
      {:else}
        <Button href="/signup">Crear cuenta</Button>
        <Button href="/login" variant="tertiary">Iniciar sesión</Button>
      {/if}
    </div>
  </div>
  <div class="closing-swell" aria-hidden="true">
    <AsciiSwell columns={200} rows={30} />
  </div>
</section>

<style>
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

  /* Each section opens on a centred headline with room above and below it. */
  .intro {
    display: flex;
    flex-direction: column;
    align-items: center;
    gap: 16px;
    padding-block: 56px 40px;
    text-align: center;
  }

  .intro h3 {
    max-width: 20ch;
  }

  .intro p {
    max-width: 640px;
    text-wrap: pretty;
  }

  .run {
    padding-bottom: 40px;
  }

  .outputs-title {
    padding-block: 20px;
    border-top: 1px solid var(--border-faint);
  }

  .outputs {
    display: grid;
    border-top: 1px solid var(--border-faint);
  }

  .output {
    padding-block: 16px;
  }

  .output + .output {
    border-top: 1px solid var(--border-faint);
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

  .open {
    display: flex;
    flex-direction: column;
    align-items: center;
    gap: 24px;
    padding-bottom: 64px;
  }

  .closing {
    position: relative;
    overflow: hidden;
  }

  /* The sea the page ends on: full strength under the call to act, faded only at the sides. */
  .closing-swell {
    display: flex;
    justify-content: center;
    mask-image: linear-gradient(to right, transparent, black 15%, black 85%, transparent);
  }

  .closing-text {
    display: flex;
    flex-direction: column;
    align-items: center;
    gap: 24px;
    padding-block: 72px 40px;
    text-align: center;
  }

  .ctas {
    display: flex;
    flex-wrap: wrap;
    justify-content: center;
    gap: 12px;
  }

  @media (min-width: 768px) {
    .outputs {
      grid-template-columns: repeat(4, 1fr);
    }

    .output {
      padding-block: 20px 24px;
    }

    .output:not(:first-child) {
      padding-inline: 24px;
    }

    .output + .output {
      border-top: 0;
      border-left: 1px solid var(--border-faint);
    }
  }

  @media (min-width: 996px) {
    .intro {
      padding-block: 96px 64px;
    }

    .run {
      padding-bottom: 64px;
    }

    .closing-text {
      padding-block: 112px 56px;
    }
  }
</style>
