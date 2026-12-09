<script lang="ts" module>
  import type { EarthquakeForm } from "#lib/schema/earthquake.js";

  export interface Preset {
    label: string;
    detail: string;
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

  function isPicked(preset: Preset): boolean {
    return JSON.stringify(preset.values) === quakeKey;
  }

  // Sign-up comes back to /new with the same source, so the visitor types nothing twice.
  const next = $derived(quake ? `/new?${earthquakeParams(quake)}` : "/new");
</script>

<div class="tool">
  <div class="presets" role="group" aria-label="Sismos para probar">
    {#each presets as preset (preset.label)}
      <button
        type="button"
        class="chip"
        aria-pressed={isPicked(preset)}
        onclick={() => (values = { ...preset.values })}
      >
        <span class="t-label-md">{preset.label}</span>
        <span class="t-mono-xs num chip-detail">{preset.detail}</span>
      </button>
    {/each}
  </div>

  <div class="body">
    <div class="fields">
      <Field label="Magnitud · Mw" error={errorOf("magnitude")}>
        {#snippet children(props)}
          <input {...props} type="number" inputmode="decimal" step="0.1" bind:value={values.magnitude} class="control num" />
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

    <section class="result" aria-label="Hora de llegada por puerto" aria-live="polite">
      {#if estimate.state === "loading"}
        <p class="t-body-sm muted calculating"><DotSpinner /> Calculando…</p>
      {/if}

      {#if estimate.state === "incomplete"}
        <p class="t-body-md muted">Complete los cinco datos.</p>
      {:else if shown && firstArrival}
        <div class:stale class="answer">
          <div>
            <p class="t-mono-xs eyebrow">Primera ola</p>
            <p class="t-h4 num">
              <ScrambleText text="{firstArrival.port} · {formatDuration(firstArrival.minutes)}" />
            </p>
          </div>
          <ArrivalTable travelTimes={shown.preview.travel_times} origin={shown.input.origin} limit={5} />
        </div>
      {:else if shown}
        <p class="t-body-md muted">Desde aquí la ola no llega a ningún puerto.</p>
      {/if}

      {#if estimate.state === "error"}
        <Alert tone="error">
          No se pudo calcular el estimado.
          <button type="button" class="retry" onclick={() => retry++}>Reintentar</button>
        </Alert>
      {/if}

      <p class="t-body-sm muted method">Método DHN: círculo máximo y velocidad empírica.</p>
    </section>
  </div>

  <div class="actions">
    <Button href="/signup?redirectTo={encodeURIComponent(next)}">Simular el mapa y los mareogramas</Button>
    <p class="t-body-sm muted">
      Requiere cuenta. <a href="/login?redirectTo={encodeURIComponent(next)}">Iniciar sesión</a>
    </p>
  </div>
</div>

<style>
  .tool {
    border-radius: 16px;
    background: var(--surface);
    box-shadow: var(--card-shadow);
    text-align: left;
  }

  .presets {
    display: flex;
    gap: 8px;
    padding: 12px;
    border-bottom: 1px solid var(--border-faint);
    overflow-x: auto;
    scrollbar-width: none;
  }

  .chip {
    display: flex;
    min-height: 44px;
    flex: none;
    flex-direction: column;
    align-items: flex-start;
    justify-content: center;
    padding: 6px 12px;
    border: 1px solid var(--border-faint);
    border-radius: 10px;
    text-align: left;
    transition:
      border-color 0.15s,
      background-color 0.15s,
      transform 0.15s var(--ease-disclosure);
  }

  .chip:hover {
    border-color: var(--ink-alpha-48);
  }

  .chip:active {
    transform: scale(0.97);
  }

  .chip[aria-pressed="true"] {
    border-color: var(--tide-100);
    background: var(--tide-12);
  }

  .chip-detail {
    color: var(--ink-alpha-64);
  }

  .body {
    display: grid;
  }

  .fields {
    display: grid;
    grid-template-columns: repeat(2, minmax(0, 1fr));
    gap: 16px;
    padding: 20px 16px;
  }

  .wide {
    grid-column: span 2;
  }

  .result {
    position: relative;
    display: flex;
    min-height: 340px;
    flex-direction: column;
    gap: 12px;
    padding: 20px 16px;
    border-top: 1px solid var(--border-faint);
  }

  .calculating {
    position: absolute;
    top: 20px;
    right: 16px;
    display: flex;
    align-items: center;
    gap: 8px;
  }

  .answer {
    display: flex;
    flex-direction: column;
    gap: 16px;
    transition: opacity 0.2s;
  }

  .answer.stale {
    opacity: 0.6;
  }

  .eyebrow {
    margin-bottom: 4px;
    color: var(--tide-ink);
    text-transform: uppercase;
  }

  .method {
    margin-top: auto;
  }

  .muted {
    color: var(--ink-alpha-64);
  }

  .retry,
  .actions a {
    color: var(--tide-ink);
    font-weight: 450;
  }

  .retry:hover,
  .actions a:hover {
    text-decoration: underline;
  }

  .actions {
    display: flex;
    flex-wrap: wrap;
    align-items: center;
    gap: 12px 16px;
    padding: 16px;
    border-top: 1px solid var(--border-faint);
  }

  @media (min-width: 768px) {
    .presets {
      flex-wrap: wrap;
      padding: 16px 24px;
    }

    .body {
      grid-template-columns: minmax(0, 5fr) minmax(0, 7fr);
    }

    .fields {
      align-content: start;
      padding: 24px;
    }

    .result {
      padding: 24px;
      border-top: 0;
      border-left: 1px solid var(--border-faint);
    }

    .calculating {
      top: 24px;
      right: 24px;
    }

    .actions {
      padding: 16px 24px;
    }
  }
</style>
