<script lang="ts">
  import { DOC_SECTIONS } from "#lib/docs.js";

  // The index lists every other page; it is itself the first entry.
  const guide = DOC_SECTIONS.map((section) => ({
    title: section.title,
    pages: section.pages.filter((link) => link.href !== "/docs"),
  }));
</script>

<p class="lead">
  Tsunami calcula cuándo llega un tsunami a los puertos del Perú y qué altura alcanza en el Pacífico, a partir de los
  datos de un sismo. Es un proyecto del equipo de investigación de rising.sh.
</p>

<h2>Qué puede hacer</h2>
<ul>
  <li>
    <strong>Simular un sismo.</strong> Usted indica magnitud, profundidad, epicentro y hora. Tsunami entrega la hora de
    llegada a 17 puertos, el mapa de altura máxima y los mareogramas. Necesita una cuenta gratuita.
  </li>
  <li>
    <strong>Ver los sismos del Perú.</strong> Cada sismo que registra la red de acelerógrafos del IGP tiene un mapa de
    sacudimiento. No necesita cuenta.
  </li>
  <li>
    <strong>Ver los pronósticos automáticos.</strong> Para cada sismo grande en el mar que publican el USGS o el IGP,
    Tsunami corre una simulación por su cuenta. No necesita cuenta.
  </li>
</ul>

<h2>Por dónde empezar</h2>
<ul>
  <li>
    <strong>Si quiere usar la app</strong>, empiece por <a href="/docs/primeros-pasos">Primera simulación</a>: simula
    el sismo de Pisco 2007 y lo compara con lo medido. <a href="/docs/conceptos">Conceptos básicos</a> explica los
    términos.
  </li>
  <li>
    <strong>Si investiga</strong>, lea <a href="/docs/teoria">El modelo físico</a>,
    <a href="/docs/validacion">Validación y límites</a> y <a href="/docs/reproducir">Reproducir y citar</a>. El cálculo
    sigue el procedimiento de la Dirección de Hidrografía y Navegación (DHN) y el código es abierto.
  </li>
  <li>
    <strong>Si quiere aportar</strong> un equipo de cálculo o cambios al código, vea
    <a href="/docs/aportar">Aportar al proyecto</a>.
  </li>
</ul>

<div class="note">
  <p>
    <strong>Tsunami no emite alertas.</strong> En el Perú las alertas de tsunami las emite la DHN.
  </p>
</div>

<h2>La guía</h2>
<div class="hub">
  {#each guide as section (section.title)}
    <section>
      <h3 class="t-mono-xs">{section.title}</h3>
      <ul class="plain">
        {#each section.pages as link (link.href)}
          <li>
            <a href={link.href}>
              <span class="t-label-md">{link.title}</span>
              <span class="t-body-sm muted">{link.summary}</span>
            </a>
          </li>
        {/each}
      </ul>
    </section>
  {/each}
</div>

<style>
  /* Columns, not a grid: sections differ in length and a grid row would leave holes beside the short ones. */
  .hub {
    margin-top: 16px;
  }

  .hub section {
    break-inside: avoid;
    padding-bottom: 24px;
  }

  @media (min-width: 640px) {
    .hub {
      columns: 2;
      column-gap: 32px;
    }
  }

  .muted {
    color: var(--ink-alpha-64);
  }

  /* One element more than the layout's prose rules, which would otherwise win on order. */
  .hub section h3 {
    margin: 0 0 4px;
    color: var(--ink-alpha-64);
    font-size: 12px;
    font-weight: 400;
    text-transform: uppercase;
  }

  .hub li {
    margin: 0;
  }

  .hub li a {
    display: flex;
    flex-direction: column;
    gap: 2px;
    margin-inline: -10px;
    padding: 8px 10px;
    border-radius: 8px;
    color: var(--ink);
    text-decoration: none;
    transition: background-color 150ms var(--ease-disclosure);
  }

  @media (hover: hover) {
    .hub li a:hover {
      background: var(--ink-alpha-4);
    }
  }
</style>
