<script lang="ts">
  import { waveAt } from "#lib/ascii.js";
  import AsciiField from "#lib/components/AsciiField.svelte";
  import CornerConnector from "#lib/components/CornerConnector.svelte";
  import HeroRun from "#lib/components/HeroRun.svelte";
  import SectionLabel from "#lib/components/SectionLabel.svelte";
  import ArrowIcon from "#lib/components/ui/ArrowIcon.svelte";
  import Button from "#lib/components/ui/Button.svelte";
  import { heroRunGateScript } from "#lib/hero-run.js";

  /** The wave behind the hero follows the replay in the card. */
  let travel = $state(1);

  const steps = [
    {
      title: "Ingrese el sismo",
      body: "Magnitud, profundidad, epicentro y hora de origen en UTC. Desde un reporte del IGP, los datos ya vienen llenos.",
    },
    {
      title: "Elija el modelo",
      body: "El pronóstico dibuja la ola en el mapa en pocos minutos. El informe DHN genera los PDF oficiales en cerca de una hora.",
    },
    {
      title: "Lea el resultado",
      body: "Altura máxima de la ola sobre el Pacífico, hora de llegada a cada puerto y el registro de cada estación.",
    },
  ];

  const audiences = [
    {
      who: "Operador de guardia",
      need: "Tiene un sismo y necesita saber a qué puertos llega la ola y cuándo.",
      href: "/signup",
      action: "Crear cuenta",
    },
    {
      who: "Investigación",
      need: "Prueba escenarios, compara modelos y descarga los resultados de cada corrida.",
      href: "/signup",
      action: "Crear cuenta",
    },
    {
      who: "Público y prensa",
      need: "Consulta los sismos que registra el IGP y su mapa de sacudimiento, sin cuenta.",
      href: "/quakes",
      action: "Ver sismos",
    },
  ];

  const limits = [
    { value: "6.5–9.5", label: "Magnitud Mw" },
    { value: "0–700 km", label: "Profundidad" },
    { value: "60°S–61°N", label: "Epicentro en el Pacífico" },
    { value: "17", label: "Puertos con hora de llegada" },
  ];
</script>

<svelte:head>
  <title>TSDHN · Pronóstico de tsunamis</title>
  <meta
    name="description"
    content="Simule un tsunami a partir de un sismo y obtenga la hora de llegada de la ola a los puertos del Perú."
  />
  <!-- eslint-disable-next-line svelte/no-at-html-tags -- a constant from hero-run.ts, no user input -->
  {@html `<script>${heroRunGateScript}</script>`}
</svelte:head>

<section class="hero" aria-labelledby="hero-title">
  <div class="art" role="img" aria-label="Una ola que crece hacia la costa">
    <AsciiField shape={waveAt(travel)} columns={150} rows={30} />
  </div>
  <div class="gutter hero-text">
    <p class="t-mono-xs kicker">Pacífico · Mw 6.5–9.5</p>
    <h1 id="hero-title" class="t-h1">
      Del sismo a la hora de llegada del tsunami, <span class="accent">en minutos</span>.
    </h1>
    <p class="t-body-xl lead">
      Ingrese los datos del sismo. TSDHN calcula la ruptura, propaga la ola por el Pacífico y
      le dice cuándo llega a cada puerto del Perú.
    </p>
    <div class="ctas">
      <Button href="/signup">Crear cuenta</Button>
      <Button href="/quakes" variant="secondary">Ver sismos recientes</Button>
    </div>
    <p class="t-body-sm signin">¿Ya tiene cuenta? <a href="/login">Inicie sesión</a></p>
  </div>
  <div class="gutter hero-run">
    <HeroRun bind:travel />
  </div>
  <div class="rule" aria-hidden="true"></div>
  <CornerConnector class="corner start" />
  <CornerConnector class="corner end" />
</section>

<section aria-labelledby="steps-title">
  <SectionLabel index={1} total={3} title="Cómo funciona" id="steps-title" />
  <ol class="grid three">
    {#each steps as step, index (step.title)}
      <li class="cell">
        <span class="t-mono-xs step">{String(index + 1).padStart(2, "0")}</span>
        <h3 class="t-h5">{step.title}</h3>
        <p class="t-body-md muted">{step.body}</p>
      </li>
    {/each}
  </ol>
</section>

<section aria-labelledby="who-title">
  <SectionLabel index={2} total={3} title="Para quién" id="who-title" />
  <ul class="grid three">
    {#each audiences as audience (audience.who)}
      <li class="cell">
        <h3 class="t-h5">{audience.who}</h3>
        <p class="t-body-md muted">{audience.need}</p>
        <a href={audience.href} class="t-label-md more">{audience.action} <ArrowIcon /></a>
      </li>
    {/each}
  </ul>
</section>

<section aria-labelledby="limits-title">
  <SectionLabel index={3} total={3} title="Alcance del modelo" id="limits-title" />
  <dl class="grid four">
    {#each limits as limit (limit.label)}
      <div class="cell">
        <dt class="t-body-sm muted">{limit.label}</dt>
        <dd class="t-h3 num">{limit.value}</dd>
      </div>
    {/each}
  </dl>
  <p class="t-body-md muted note">
    Los puertos van de La Cruz a Arica. Fuera de estos rangos el formulario no acepta el sismo.
  </p>
</section>

<section class="band closing gutter" aria-labelledby="closing-title">
  <h2 id="closing-title" class="t-h3">Cree una cuenta y corra su primera simulación.</h2>
  <div class="ctas">
    <Button href="/signup">Crear cuenta</Button>
    <Button href="/login" variant="tertiary">Iniciar sesión</Button>
  </div>
</section>

<style>
  .hero {
    position: relative;
    display: flex;
    flex-direction: column;
    overflow: hidden;
  }

  /* Below 996px the text fills the width, so the wave follows it instead of sitting under it. */
  .art {
    order: 1;
    align-self: flex-end;
    margin-top: -32px;
    opacity: 0.5;
    pointer-events: none;
    user-select: none;
    mask-image: linear-gradient(to right, transparent, black 40%);
  }

  .hero-text {
    position: relative;
    max-width: 760px;
    padding-block: 64px 72px;
  }

  .hero-run {
    position: relative;
    padding-bottom: 48px;
  }

  /* The head script marks a page whose replay will play; hide the finished wave until it starts. */
  :global(html[data-hero-run="pending"]) .art {
    opacity: 0;
  }

  .kicker {
    color: var(--heat-ink);
    text-transform: uppercase;
  }

  h1,
  h2,
  h3 {
    text-wrap: balance;
  }

  h1 {
    margin-top: 16px;
  }

  .accent {
    color: var(--heat-ink);
  }

  .lead {
    max-width: 600px;
    margin-top: 16px;
    color: var(--ink-alpha-64);
    text-wrap: pretty;
  }

  .ctas {
    display: flex;
    flex-wrap: wrap;
    gap: 12px;
    margin-top: 32px;
  }

  .signin {
    margin-top: 16px;
    color: var(--ink-alpha-64);
  }

  .signin a {
    color: var(--heat-ink);
    font-weight: 450;
  }

  .signin a:hover {
    text-decoration: underline;
  }

  .rule {
    position: absolute;
    bottom: -1px;
    left: calc(50% - 50vw);
    width: 100vw;
    height: 1px;
    background: var(--border-faint);
  }

  .hero :global(.corner) {
    position: absolute;
    bottom: -11px;
    contain: layout paint;
  }

  .hero :global(.corner.start) {
    left: -10.5px;
  }

  .hero :global(.corner.end) {
    right: -10.5px;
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

  .step {
    color: var(--heat-ink);
  }

  .muted {
    color: var(--ink-alpha-64);
  }

  .more {
    display: inline-flex;
    min-height: 44px;
    align-items: center;
    gap: 6px;
    margin-top: auto;
    color: var(--heat-ink);
  }

  .more:hover {
    text-decoration: underline;
  }

  dd {
    order: -1;
  }

  /* The note reads with the stats above it, so it takes their inset, not the page gutter. */
  .note {
    padding: 20px 16px 48px;
    border-top: 1px solid var(--border-faint);
  }

  .closing {
    display: flex;
    flex-direction: column;
    gap: 8px;
    padding-block: 56px;
  }

  .closing .ctas {
    margin-top: 16px;
  }

  @media (min-width: 640px) {
    .cell,
    .note {
      padding-inline: 32px;
    }

    .hero-text {
      padding-block: 88px 96px;
    }
  }

  @media (min-width: 768px) {
    .three {
      grid-template-columns: repeat(3, 1fr);
    }

    .four {
      grid-template-columns: repeat(4, 1fr);
    }

    .cell + .cell {
      border-top: 0;
      border-left: 1px solid var(--border-faint);
    }

    .more {
      min-height: 32px;
    }
  }

  @media (min-width: 996px) {
    .hero {
      display: grid;
      grid-template-columns: minmax(0, 1fr) 460px;
      align-items: center;
      column-gap: 48px;
    }

    .hero-text {
      padding-block: 120px 128px;
    }

    /* The grid gap already separates the card from the text; only the outer edge keeps the gutter. */
    .hero-run {
      padding-bottom: 0;
      padding-left: 0;
    }

    .art {
      position: absolute;
      right: 0;
      bottom: 0;
      margin-top: 0;
    }
  }
</style>
