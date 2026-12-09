<script lang="ts" module>
  import type { EarthquakeForm } from "#lib/schema/earthquake.js";

  export interface Preset {
    label: string;
    /** Magnitude and region, in the mono line beside the label. */
    detail: string;
    /** Where and when, in one short line. */
    note: string;
    values: EarthquakeForm;
  }
</script>

<script lang="ts">
  import { untrack } from "svelte";

  import { formatDuration, portArrivals } from "#lib/arrivals.js";
  import ArrivalTable from "#lib/components/ArrivalTable.svelte";
  import ScrambleText from "#lib/components/ScrambleText.svelte";
  import Alert from "#lib/components/ui/Alert.svelte";
  import Button from "#lib/components/ui/Button.svelte";
  import DotSpinner from "#lib/components/ui/DotSpinner.svelte";
  import Field from "#lib/components/ui/Field.svelte";
  import { type Estimate, isStale, requestEstimate, shownResult } from "#lib/estimate.js";
  import { earthquakeParams, earthquakeSchema } from "#lib/schema/earthquake.js";

  let { presets }: { presets: Preset[] } = $props();

  // The first preset fills the fields, so a visitor sees ports before typing anything.
  let values = $state<EarthquakeForm>({ ...untrack(() => presets[0].values) });
  let estimate = $state<Estimate>({ state: "incomplete" });
  let retry = $state(0);
  let magnitudeInput = $state<HTMLInputElement>();

  const parsed = $derived(earthquakeSchema.safeParse(values));
  // A string, so an edit that leaves the source equal asks for no new estimate.
  const quakeKey = $derived(JSON.stringify(parsed.data ?? null));
  const quake = $derived(JSON.parse(quakeKey) as EarthquakeForm | null);

  $effect(() => {
    void retry;
    if (!quake) {
      estimate = { state: "incomplete" };
      return;
    }
    const last = untrack(() => shownResult(estimate));
    return requestEstimate(quake, last, (next) => (estimate = next));
  });

  const shown = $derived(shownResult(estimate));
  const stale = $derived(isStale(estimate));
  const firstArrival = $derived(
    shown ? portArrivals(shown.preview.travel_times, shown.input.origin)[0] : undefined,
  );

  function errorOf(field: keyof EarthquakeForm): string | undefined {
    return parsed.error?.issues.find((issue) => issue.path[0] === field)?.message;
  }

  // -1 when the fields hold a quake of the visitor's own.
  const picked = $derived(presets.findIndex((preset) => JSON.stringify(preset.values) === quakeKey));

  function editOwn() {
    magnitudeInput?.focus();
    magnitudeInput?.select();
  }

  // Sign-up comes back to /new with the same source, so the visitor types nothing twice.
  const next = $derived(quake ? `/new?${earthquakeParams(quake)}` : "/new");
</script>

<div class="tool">
  <div class="tabs" role="group" aria-label="Sismos para probar">
    {#each presets as preset, i (preset.label)}
      <button type="button" class="tab" aria-pressed={picked === i} onclick={() => (values = { ...preset.values })}>
        <span class="tab-head">
          <span class="t-label-lg tab-label">{preset.label}</span>
          <span class="t-mono-xs num muted">{preset.detail}</span>
        </span>
        <span class="t-body-sm muted">{preset.note}</span>
      </button>
    {/each}
    <button type="button" class="tab" aria-pressed={picked === -1} onclick={editOwn}>
      <span class="t-label-lg tab-label">Otro sismo</span>
      <span class="t-body-sm muted">Magnitud, profundidad, epicentro y hora.</span>
    </button>
  </div>

  <div class="stage">
    <div class="headline">
      <svg class="wave" viewBox="0 0 24 24" aria-hidden="true">
        <path d="M2 14c2.5 0 2.5-3 5-3s2.5 3 5 3 2.5-3 5-3 2.5 3 5 3" />
        <path d="M2 20c2.5 0 2.5-3 5-3s2.5 3 5 3 2.5-3 5-3 2.5 3 5 3" opacity="0.45" />
      </svg>
      {#if firstArrival}
        <p class="t-label-lg num">
          <ScrambleText text="Primera ola: {firstArrival.port}, {formatDuration(firstArrival.minutes)}" />
        </p>
      {:else}
        <p class="t-label-lg muted">Primera ola</p>
      {/if}
      {#if estimate.state === "loading"}
        <span class="t-body-sm muted calculating"><DotSpinner /> Calculando…</span>
      {/if}
    </div>

    <section class="result" aria-label="Hora de llegada por puerto" aria-live="polite">
      {#if estimate.state === "incomplete"}
        <p class="t-body-md muted">Complete los cinco datos.</p>
      {:else if shown && firstArrival}
        {#key shown}
          <div class:stale class="answer">
            <ArrivalTable travelTimes={shown.preview.travel_times} origin={shown.input.origin} limit={6} />
          </div>
        {/key}
      {:else if shown}
        <p class="t-body-md muted">Desde aquí la ola no llega a ningún puerto.</p>
      {/if}

      {#if estimate.state === "error"}
        <Alert tone="error">
          No se pudo calcular el estimado.
          <button type="button" class="link" onclick={() => retry++}>Reintentar</button>
        </Alert>
      {/if}
    </section>

    <div class="params" role="group" aria-label="Parámetros del sismo">
      <p class="t-mono-xs params-title">Parámetros</p>
      <div class="fields">
        <Field label="Magnitud · Mw" error={errorOf("magnitude")}>
          {#snippet children(props)}
            <input
              {...props}
              bind:this={magnitudeInput}
              type="number"
              inputmode="decimal"
              step="0.1"
              bind:value={values.magnitude}
              class="control num"
            />
          {/snippet}
        </Field>
        <Field label="Profundidad · km" error={errorOf("depth")}>
          {#snippet children(props)}
            <input {...props} type="number" inputmode="decimal" step="1" bind:value={values.depth} class="control num" />
          {/snippet}
        </Field>
        <Field label="Latitud" error={errorOf("latitude")}>
          {#snippet children(props)}
            <input
              {...props}
              type="number"
              inputmode="decimal"
              step="0.0001"
              placeholder="-13.39"
              bind:value={values.latitude}
              class="control num"
            />
          {/snippet}
        </Field>
        <Field label="Longitud" error={errorOf("longitude")}>
          {#snippet children(props)}
            <input
              {...props}
              type="number"
              inputmode="decimal"
              step="0.0001"
              placeholder="-76.60"
              bind:value={values.longitude}
              class="control num"
            />
          {/snippet}
        </Field>
        <div class="wide">
          <Field label="Origen · UTC" error={errorOf("datetime")}>
            {#snippet children(props)}
              <input {...props} type="datetime-local" bind:value={values.datetime} class="control num" />
            {/snippet}
          </Field>
        </div>
      </div>
    </div>

    <div class="strip">
      <p class="t-body-sm muted">
        Método DHN: círculo máximo y velocidad empírica. La simulación agrega el mapa de alturas y los mareogramas.
      </p>
      <div class="actions">
        <Button href="/signup?redirectTo={encodeURIComponent(next)}">Simular este sismo</Button>
        <a class="t-label-md link" href="/login?redirectTo={encodeURIComponent(next)}">Iniciar sesión</a>
      </div>
    </div>
  </div>
</div>

<style>
  /* The tool is part of the page grid: it shares the column's rails and draws
     only inner rules. The parameters card is its one raised surface. */
  .tool {
    display: grid;
    text-align: left;
  }

  .tabs {
    display: flex;
    border-bottom: 1px solid var(--border-faint);
    overflow-x: auto;
    scrollbar-width: none;
  }

  .tab {
    position: relative;
    display: flex;
    width: 220px;
    flex: none;
    flex-direction: column;
    gap: 6px;
    padding: 16px;
    text-align: left;
    transition: background-color 0.25s var(--ease-panel);
  }

  .tab + .tab {
    border-left: 1px solid var(--border-faint);
  }

  /* The accent bar runs along the bottom on the strip and the left in the column. */
  .tab::before {
    position: absolute;
    inset: auto 0 0;
    height: 2px;
    background: var(--tide-100);
    content: "";
    transform: scaleX(0);
    transform-origin: left;
    transition: transform 0.45s var(--ease-disclosure);
  }

  .tab:hover {
    background: var(--ink-alpha-4);
  }

  .tab[aria-pressed="true"] {
    background: var(--tide-6);
  }

  .tab[aria-pressed="true"]::before {
    transform: none;
  }

  .tab-head {
    display: flex;
    align-items: baseline;
    justify-content: space-between;
    gap: 12px;
  }

  .tab-label {
    transition: color 0.2s;
  }

  .tab[aria-pressed="true"] .tab-label {
    color: var(--tide-ink);
  }

  .stage {
    position: relative;
    display: flex;
    min-width: 0;
    flex-direction: column;
  }

  .headline {
    display: flex;
    min-height: 64px;
    align-items: center;
    gap: 12px;
    padding-inline: 16px;
    border-bottom: 1px solid var(--border-faint);
  }

  .wave {
    width: 22px;
    height: 22px;
    flex: none;
    fill: none;
    stroke: var(--tide-100);
    stroke-linecap: round;
    stroke-width: 1.75;
  }

  .calculating {
    display: flex;
    align-items: center;
    gap: 8px;
    margin-left: auto;
  }

  .result {
    display: flex;
    min-height: 320px;
    flex-direction: column;
    gap: 12px;
    padding: 8px 16px 16px;
  }

  .result > p {
    padding-top: 16px;
  }

  .answer {
    transition: opacity 0.2s;
  }

  .answer.stale {
    opacity: 0.5;
  }

  /* A new result sweeps in row by row, the wave reaching port after port. */
  .answer :global(tbody tr) {
    animation: arrive 0.6s var(--ease-disclosure) both;
  }

  .answer :global(tbody tr:nth-child(2)) {
    animation-delay: 50ms;
  }

  .answer :global(tbody tr:nth-child(3)) {
    animation-delay: 100ms;
  }

  .answer :global(tbody tr:nth-child(4)) {
    animation-delay: 150ms;
  }

  .answer :global(tbody tr:nth-child(5)) {
    animation-delay: 200ms;
  }

  .answer :global(tbody tr:nth-child(n + 6)) {
    animation-delay: 250ms;
  }

  @keyframes arrive {
    from {
      opacity: 0;
      transform: translateX(-20px);
    }
  }

  .params {
    display: flex;
    flex-direction: column;
    gap: 16px;
    margin: 0 16px 16px;
    padding: 16px;
    border-radius: 16px;
    background: var(--surface);
    box-shadow: var(--float-shadow);
  }

  .params-title {
    color: var(--tide-ink);
    text-transform: uppercase;
  }

  .fields {
    display: grid;
    grid-template-columns: repeat(2, minmax(0, 1fr));
    gap: 12px;
  }

  .wide {
    grid-column: span 2;
  }

  .strip {
    display: flex;
    flex-direction: column;
    gap: 16px;
    padding: 24px 16px;
    border-top: 1px solid var(--border-faint);
  }

  .strip p {
    max-width: 52ch;
  }

  .actions {
    display: flex;
    flex-wrap: wrap;
    align-items: center;
    gap: 12px 20px;
  }

  .muted {
    color: var(--ink-alpha-64);
  }

  .link {
    color: var(--tide-ink);
    font-weight: 450;
  }

  .link:hover {
    text-decoration: underline;
  }

  @media (min-width: 640px) {
    .headline,
    .result,
    .strip {
      padding-inline: 32px;
    }

    .params {
      margin-inline: 32px;
    }
  }

  /* From here the tabs stand in a column on the left, and the parameters
     float over the results' right side, overlapping the headline row. */
  @media (min-width: 996px) {
    .tool {
      grid-template-columns: 300px minmax(0, 1fr);
    }

    .tabs {
      flex-direction: column;
      border-right: 1px solid var(--border-faint);
      border-bottom: 0;
      overflow: visible;
    }

    .tab {
      width: auto;
      min-height: 112px;
      justify-content: center;
      padding: 16px 24px;
    }

    .tab + .tab {
      border-top: 1px solid var(--border-faint);
      border-left: 0;
    }

    .tab::before {
      inset: 0 auto 0 0;
      width: 3px;
      height: auto;
      transform: scaleY(0);
      transform-origin: top;
    }

    /* Both rows leave the card's width free, so no text runs under it. */
    .headline,
    .result {
      padding-right: 320px;
    }

    .result {
      min-height: 440px;
      flex: 1;
    }

    .params {
      position: absolute;
      top: 24px;
      right: 24px;
      width: 272px;
      margin: 0;
      border-radius: 20px;
      background: color-mix(in srgb, var(--surface) 88%, transparent);
      backdrop-filter: blur(4px);
      animation: float-in 0.8s var(--ease-disclosure) 0.4s both;
    }

    .fields {
      grid-template-columns: minmax(0, 1fr);
    }

    .wide {
      grid-column: auto;
    }

    .strip {
      flex-direction: row;
      align-items: center;
      justify-content: space-between;
      gap: 24px;
    }

    .strip p {
      max-width: 40ch;
    }
  }

  @keyframes float-in {
    from {
      opacity: 0;
      transform: translateY(24px) scale(0.97);
    }
  }

  @media (prefers-reduced-motion: reduce) {
    .answer :global(tbody tr),
    .params {
      animation: none;
    }
  }
</style>
