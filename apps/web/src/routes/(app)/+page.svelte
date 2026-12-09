<script lang="ts">
  import { waveAt } from "#lib/ascii.js";
  import AsciiField from "#lib/components/AsciiField.svelte";
  import CornerConnector from "#lib/components/CornerConnector.svelte";
  import EstimateTool, { type Preset } from "#lib/components/EstimateTool.svelte";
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
      detail: "Mw 8.0 · Perú",
      values: { magnitude: 8.0, depth: 39, latitude: -13.386, longitude: -76.603, datetime: "2007-08-15T23:40" },
    },
    {
      label: "Maule 2010",
      detail: "Mw 8.8 · Chile",
      values: { magnitude: 8.8, depth: 23, latitude: -36.122, longitude: -72.898, datetime: "2010-02-27T06:34" },
    },
    {
      label: "Iquique 2014",
      detail: "Mw 8.2 · Chile",
      values: { magnitude: 8.2, depth: 25, latitude: -19.6097, longitude: -70.7691, datetime: "2014-04-01T23:46" },
    },
    {
      label: "Illapel 2015",
      detail: "Mw 8.3 · Chile",
      values: { magnitude: 8.3, depth: 22, latitude: -31.5729, longitude: -71.6744, datetime: "2015-09-16T22:54" },
    },
  ];

  const presets = $derived<Preset[]>(
    data.reportPreset
      ? [
          ...WORKED,
          {
            label: "Último reporte IGP",
            detail: `M ${formatMagnitude(data.reportPreset.values.magnitude)} · n.º ${data.reportPreset.number}`,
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
    { title: "Hora de llegada", body: "La primera ola en cada uno de los 17 puertos, en hora UTC y en tiempo desde el sismo." },
    { title: "Mapa de altura", body: "La altura máxima de la ola sobre el Pacífico, en un mapa que se puede recorrer." },
    { title: "Mareogramas", body: "El nivel del mar en cada estación, minuto a minuto, junto a la marea del día." },
    { title: "Informe DHN", body: "Con el modelo DHN, los PDF del procedimiento oficial, en cerca de una hora." },
  ];

  const limits = [
    { value: "6.5–9.5", label: "Magnitud Mw" },
    { value: "0–700 km", label: "Profundidad" },
    { value: "60°S–61°N", label: "Epicentro en el Pacífico" },
    { value: "17", label: "Puertos, de La Cruz a Arica" },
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
    content="Elija un sismo del Pacífico y vea en segundos cuándo llega la ola a cada puerto, de La Cruz a Arica. Gratis y sin cuenta."
  />
</svelte:head>

<section class="hero" aria-labelledby="hero-title">
  <div class="art" role="img" aria-label="Una ola que crece hacia la costa">
    <AsciiField shape={waveAt(1)} columns={150} rows={30} />
  </div>
  <div class="gutter hero-text">
    <p class="t-mono-xs kicker">Pacífico · Mw 6.5–9.5 · Sin cuenta</p>
    <h1 id="hero-title" class="t-h1">La hora de llegada a cada puerto, <span class="accent">en segundos</span>.</h1>
    <p class="t-body-xl lead">
      Elija un sismo real o escriba uno. Verá cuándo llega la primera ola a 17 puertos, de La Cruz a Arica.
    </p>
  </div>
  <div class="gutter hero-tool">
    <EstimateTool {presets} />
  </div>
  <div class="rule" aria-hidden="true"></div>
  <CornerConnector class="corner start" />
  <CornerConnector class="corner end" />
</section>

<section aria-labelledby="live-title">
  <SectionLabel index={1} total={5} title="En vivo" id="live-title" />
  <div class="intro gutter">
    <h3 class="t-h3">Corre solo, <span class="accent">con cada sismo</span>.</h3>
    <p class="t-body-lg muted">
      Cada reporte del IGP llega con su mapa de sacudimiento. Cada sismo del USGS de magnitud 7 o más en el mar
      lanza una simulación de pronóstico sin que nadie la pida.
    </p>
  </div>
  <div class="grid two">
    <div class="cell">
      <p class="t-mono-xs label">Reportes del IGP</p>
      {#if data.recentQuakes === null}
        <p class="t-body-md muted">Los reportes no están disponibles por ahora.</p>
      {:else if data.recentQuakes.length === 0}
        <p class="t-body-md muted">Aún no hay reportes con mapa.</p>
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
      <a href="/quakes" class="t-label-md more">Ver todos los sismos <ArrowIcon /></a>
    </div>
    <div class="cell">
      <p class="t-mono-xs label">Pronóstico automático</p>
      {#if data.latestForecast === null}
        <p class="t-body-md muted">Los pronósticos no están disponibles por ahora.</p>
      {:else if data.latestForecast.length === 0}
        <p class="t-body-md muted">
          Ninguno por ahora. Se crea uno cuando el USGS publica un sismo de magnitud 7 o más en el mar.
        </p>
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
      <a href="/forecasts" class="t-label-md more">Ver los pronósticos <ArrowIcon /></a>
    </div>
  </div>
</section>

<section aria-labelledby="sea-title">
  <SectionLabel index={2} total={5} title="Contra el mar" id="sea-title" />
  <div class="intro gutter">
    <h3 class="t-h3">Comparado con lo que <span class="accent">midieron las boyas</span>.</h3>
    <p class="t-body-lg muted">
      La simulación de pronóstico, corrida para cuatro sismos reales, frente a las boyas DART en mar abierto. La
      forma de la ola coincide en buena parte; la altura puede errar hasta por un factor de tres.
    </p>
  </div>
  <div class="table-wrap gutter">
    <table class="t-body-md">
      <thead>
        <tr class="t-label-xs head">
          <th scope="col">Sismo y boya</th>
          <th scope="col" class="end">Medido</th>
          <th scope="col" class="end">Simulado</th>
          <th scope="col" class="end">Correlación</th>
        </tr>
      </thead>
      <tbody class="num">
        {#each buoys as row (`${row.event}-${row.buoy}`)}
          <tr>
            <th scope="row" class="t-label-md">
              {row.event}
              <span class="buoy t-mono-xs muted">{row.buoy}</span>
            </th>
            <td class="end">{row.record} cm</td>
            <td class="end">{row.model} cm</td>
            <td class="end">{row.r.toFixed(2)}</td>
          </tr>
        {/each}
      </tbody>
    </table>
    <p class="t-body-sm muted method">
      Altura máxima de la ola en la boya y correlación de la serie, con la falla única que corre la app y la
      batimetría ETOPO 2022 a 1′. Se reproduce con <code class="t-mono-sm">python -m tsunami.events</code>; el
      detalle está en <a href={EVENTS_DOC_URL}>docs/events.md</a>.
    </p>
  </div>
</section>

<section aria-labelledby="outputs-title">
  <SectionLabel index={3} total={5} title="Qué entrega" id="outputs-title" />
  <div class="intro gutter">
    <h3 class="t-h3">Una simulación, <span class="accent">cuatro resultados</span>.</h3>
    <p class="t-body-lg muted">
      Con una cuenta, cada simulación guarda lo que pide un estudio o un turno de guardia. El pronóstico tarda
      unos minutos.
    </p>
  </div>
  <ul class="grid four">
    {#each outputs as output, index (output.title)}
      <li class="cell">
        <span class="t-mono-xs label">{String(index + 1).padStart(2, "0")}</span>
        <h4 class="t-h5">{output.title}</h4>
        <p class="t-body-md muted">{output.body}</p>
      </li>
    {/each}
  </ul>
</section>

<section aria-labelledby="open-title">
  <SectionLabel index={4} total={5} title="Abierto" id="open-title" />
  <div class="intro gutter">
    <h3 class="t-h3">El código es <span class="accent">abierto</span>.</h3>
    <p class="t-body-lg muted">
      Licencia MIT. El modelo, la app y las comparaciones están en el repositorio, y el mismo estimado corre en
      su terminal.
    </p>
  </div>
  <div class="gutter open">
    <div class="command">
      <code class="t-mono-sm">{COMMAND}</code>
      <button type="button" class="t-label-xs copy" onclick={copyCommand}>{copied ? "Copiado" : "Copiar"}</button>
    </div>
    <a href={REPO_URL} class="t-label-md more">risinghq/tsunami en GitHub <ArrowIcon /></a>
  </div>
</section>

<section aria-labelledby="limits-title">
  <SectionLabel index={5} total={5} title="Límites" id="limits-title" />
  <div class="intro gutter">
    <h3 class="t-h3">Lo que <span class="accent">no hace</span>.</h3>
    <p class="t-body-lg muted">
      No es una alerta oficial: las alertas de tsunami en el Perú las emite la Dirección de Hidrografía y
      Navegación. Fuera de estos rangos, el estimado no acepta el sismo.
    </p>
  </div>
  <dl class="grid four">
    {#each limits as limit (limit.label)}
      <div class="cell">
        <dt class="t-body-sm muted">{limit.label}</dt>
        <dd class="t-h3 num">{limit.value}</dd>
      </div>
    {/each}
  </dl>
</section>

<section class="band closing gutter" aria-labelledby="closing-title">
  <h2 id="closing-title" class="t-h3">Pruebe con un sismo. Sin cuenta.</h2>
  <div class="ctas">
    <Button href="#hero-title">Calcular la llegada</Button>
    <Button href="/signup" variant="tertiary">Crear cuenta</Button>
  </div>
</section>

<style>
  .hero {
    position: relative;
    display: flex;
    flex-direction: column;
    overflow: hidden;
  }

  .art {
    position: absolute;
    top: 0;
    right: 0;
    opacity: 0.35;
    pointer-events: none;
    user-select: none;
    mask-image: linear-gradient(to right, transparent, black 40%);
  }

  .hero-text {
    position: relative;
    max-width: 820px;
    padding-block: 56px 32px;
  }

  .hero-tool {
    position: relative;
    padding-bottom: 48px;
  }

  .kicker,
  .label {
    color: var(--heat-ink);
    text-transform: uppercase;
  }

  h1,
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
    max-width: 620px;
    margin-top: 16px;
    color: var(--ink-alpha-64);
    text-wrap: pretty;
  }

  .muted {
    color: var(--ink-alpha-64);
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

  .intro {
    display: flex;
    max-width: 760px;
    flex-direction: column;
    gap: 12px;
    padding-block: 40px 32px;
  }

  .intro p {
    text-wrap: pretty;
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
  }

  .row:hover .t-label-md {
    color: var(--heat-ink);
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
    color: var(--heat-ink);
  }

  .more:hover,
  .method a:hover {
    text-decoration: underline;
  }

  .table-wrap {
    overflow-x: auto;
    padding-bottom: 40px;
  }

  table {
    width: 100%;
    border-collapse: collapse;
  }

  th,
  td {
    padding: 12px 16px 12px 0;
    border-bottom: 1px solid var(--border-faint);
    text-align: left;
    white-space: nowrap;
  }

  .head th {
    color: var(--ink-alpha-64);
    font-weight: inherit;
  }

  th:last-child,
  td:last-child {
    padding-right: 0;
  }

  .buoy {
    display: block;
    margin-top: 2px;
  }

  .end {
    text-align: right;
  }

  .method {
    max-width: 760px;
    margin-top: 16px;
  }

  .method a {
    color: var(--heat-ink);
  }

  .open {
    display: flex;
    flex-direction: column;
    align-items: flex-start;
    gap: 16px;
    padding-bottom: 48px;
  }

  .command {
    display: flex;
    max-width: 100%;
    align-items: center;
    gap: 16px;
    padding: 12px 12px 12px 16px;
    border: 1px solid var(--border-faint);
    border-radius: 10px;
    background: var(--ink-alpha-2);
  }

  .command code {
    overflow-x: auto;
    white-space: nowrap;
  }

  .copy {
    flex: none;
    min-height: 32px;
    padding: 0 10px;
    border: 1px solid var(--border-faint);
    border-radius: 8px;
  }

  .copy:hover {
    border-color: var(--ink-alpha-48);
  }

  dd {
    order: -1;
  }

  .closing {
    display: flex;
    flex-direction: column;
    gap: 8px;
    padding-block: 56px;
  }

  .ctas {
    display: flex;
    flex-wrap: wrap;
    gap: 12px;
    margin-top: 16px;
  }

  @media (min-width: 640px) {
    .cell {
      padding-inline: 32px;
    }

    .hero-text {
      padding-block: 80px 40px;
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
    .hero-text {
      padding-block: 104px 48px;
    }

    .hero-tool {
      padding-bottom: 64px;
    }
  }
</style>
