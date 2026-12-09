<script lang="ts">
  import { tick, untrack } from "svelte";
  import { MediaQuery } from "svelte/reactivity";
  import { superForm } from "sveltekit-superforms";
  import { zod4Client } from "sveltekit-superforms/adapters";

  import { formatDuration, portArrivals } from "#lib/arrivals.js";
  import ArrivalTable from "#lib/components/ArrivalTable.svelte";
  import Map from "#lib/components/Map.svelte";
  import SourceDetails from "#lib/components/SourceDetails.svelte";
  import Alert from "#lib/components/ui/Alert.svelte";
  import Button from "#lib/components/ui/Button.svelte";
  import DotSpinner from "#lib/components/ui/DotSpinner.svelte";
  import ErrorSummary from "#lib/components/ui/ErrorSummary.svelte";
  import Field from "#lib/components/ui/Field.svelte";
  import { parseDecimal } from "#lib/decimal.js";
  import { type Estimate, isStale, requestEstimate, shownResult } from "#lib/estimate.js";
  import { type EarthquakeForm, earthquakeSchema } from "#lib/schema/earthquake.js";
  import type { Model } from "#lib/schema/model.js";
  import { simulationSchema } from "#lib/schema/simulation.js";

  let { data } = $props();

  let summary = $state<ErrorSummary>();

  // The form validates once, on submit, and then lists every problem in one summary. The
  // numbers travel as JSON, so a field holds what the person typed and the form holds the
  // parsed value: NaN for text that is no number, null for an empty field.
  const { form, errors, enhance, submitting, message } = superForm(untrack(() => data.form), {
    validators: zod4Client(simulationSchema),
    validationMethod: "submit-only",
    dataType: "json",
    resetForm: false,
    autoFocusOnError: false,
    scrollToError: "off",
    onUpdated: async ({ form: result }) => {
      if (result.valid) return;
      await tick();
      summary?.focus();
    },
  });

  type NumberKey = "magnitude" | "depth" | "latitude" | "longitude";

  const FIELDS: { key: NumberKey; label: string; hint: string; hemisphere?: boolean }[] = [
    { key: "magnitude", label: "Magnitud (Mw)", hint: "De 6.5 a 9.5" },
    { key: "depth", label: "Profundidad del foco (km)", hint: "De 0 a 700" },
    {
      key: "latitude",
      label: "Latitud (grados)",
      hint: "Sur es negativo: -12.05 o 12.05 S",
      hemisphere: true,
    },
    {
      key: "longitude",
      label: "Longitud (grados)",
      hint: "Oeste es negativo: -77.04 o 77.04 O",
      hemisphere: true,
    },
  ];

  const MODEL_CHOICES: { value: Model; title: string; text: string }[] = [
    { value: "forecast", title: "Pronóstico", text: "Listo en unos minutos, con mapas y mareogramas." },
    { value: "legacy", title: "DHN", text: "El procedimiento de la DHN. Tarda cerca de una hora y entrega mapas en PDF." },
  ];

  const ERROR_ORDER = [
    ...FIELDS.map((f) => ({ key: f.key, id: f.key })),
    { key: "datetime", id: "datetime" },
    { key: "model", id: "model-forecast" },
  ] as const;

  const asText = (value: number | null | undefined) =>
    typeof value === "number" && Number.isFinite(value) ? String(value) : "";

  let text = $state(
    untrack(() => ({
      magnitude: asText($form.magnitude),
      depth: asText($form.depth),
      latitude: asText($form.latitude),
      longitude: asText($form.longitude),
    })),
  );

  function onNumberInput(key: NumberKey, hemisphere = false) {
    const value = parseDecimal(text[key], { hemisphere });
    ($form as Record<NumberKey, number | null>)[key] = value ?? null;
  }

  // A tap on the map moves the epicentre, so the typed coordinates follow it.
  function placeLat(value: number | null) {
    $form.latitude = value as number;
    text.latitude = asText(value);
  }

  function placeLon(value: number | null) {
    $form.longitude = value as number;
    text.longitude = asText(value);
  }

  const problems = $derived(
    ERROR_ORDER.flatMap(({ key, id }) => {
      const error = $errors[key];
      const first = Array.isArray(error) ? error[0] : error;
      return first ? [{ id, text: first }] : [];
    }),
  );

  let estimate = $state<Estimate>({ state: "incomplete" });
  let retry = $state(0);

  // A string, so a change of model alone leaves it equal and asks for no new estimate.
  const quakeKey = $derived(JSON.stringify(earthquakeSchema.safeParse($form).data ?? null));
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

  // The newest result, or the previous one dimmed while an edit is pending. It is always
  // read with the event it was computed for, never the form's.
  const shown = $derived(shownResult(estimate));
  const stale = $derived(isStale(estimate));
  const arrivals = $derived(shown ? portArrivals(shown.preview.travel_times, shown.input.origin) : []);
  const firstArrival = $derived(arrivals[0]);
  // The fault outline belongs to the epicentre it was computed for, so it is drawn only
  // while the marker still sits there.
  const faultCorners = $derived(
    estimate.state === "ready"
      ? estimate.result.preview.calculation.rectangle_corners.map((c) => ({ lat: c.lat, lon: c.lon }))
      : null,
  );

  // The panels float over the map only on a wide screen; there the map keeps the epicentre
  // in the open space between them.
  const wide = new MediaQuery("min-width: 996px");
  const padding = $derived(
    wide.current ? { top: 16, right: 432, bottom: 16, left: 432 } : { top: 0, right: 0, bottom: 0, left: 0 },
  );

  // A stray Enter in a number field would start a job, so only Ctrl or Cmd with Enter
  // submits from the keyboard.
  function onKeydown(event: KeyboardEvent) {
    if (event.key !== "Enter") return;
    const target = event.target as HTMLElement;
    if (!target.matches("input")) return;
    event.preventDefault();
    if (event.metaKey || event.ctrlKey) (event.currentTarget as HTMLFormElement).requestSubmit();
  }
</script>

<svelte:head>
  <title>{problems.length ? `Error (${problems.length}): ` : ""}Nueva simulación · Tsunami</title>
</svelte:head>

<div class="stage">
  <Map
    bind:lat={() => $form.latitude, placeLat}
    bind:lon={() => $form.longitude, placeLon}
    {faultCorners}
    {padding}
    bleed
    cooperative={!wide.current}
    class="map"
  />

  <!-- The handler only reacts to keys pressed inside the form's own inputs. -->
  <!-- svelte-ignore a11y_no_noninteractive_element_interactions -->
  <form method="POST" use:enhance onkeydown={onKeydown} novalidate class="panel config">
    <header class="head">
      <h1 class="t-title-h5">Nueva simulación</h1>
      <p class="t-body-sm muted">Toque el mapa para fijar el epicentro o escriba sus coordenadas.</p>
    </header>

    <ErrorSummary bind:this={summary} {problems} />

    <fieldset class="group">
      <legend class="t-label-sm legend">Sismo</legend>
      {#each FIELDS as field (field.key)}
        <Field id={field.key} label={field.label} hint={field.hint} error={$errors[field.key]}>
          {#snippet children(props)}
            <input
              {...props}
              type="text"
              inputmode={field.hemisphere ? "text" : "decimal"}
              autocomplete="off"
              spellcheck="false"
              bind:value={text[field.key]}
              oninput={() => onNumberInput(field.key, field.hemisphere)}
              class="control num"
              class:short={!field.hemisphere}
            />
          {/snippet}
        </Field>
      {/each}
      <Field id="datetime" label="Fecha y hora del sismo (UTC)" error={$errors.datetime}>
        {#snippet children(props)}
          <input {...props} type="datetime-local" bind:value={$form.datetime} class="control num" />
        {/snippet}
      </Field>
    </fieldset>

    <fieldset class="group">
      <legend class="t-label-sm legend">Modelo</legend>
      {#if $errors.model}
        <p class="t-body-sm model-error">{$errors.model[0]}</p>
      {/if}
      <div class="models">
        {#each MODEL_CHOICES as choice (choice.value)}
          <label class="choice">
            <input id="model-{choice.value}" type="radio" name="model" value={choice.value} bind:group={$form.model} />
            <span class="choice-text">
              <strong class="t-label-md">{choice.title}</strong>
              <span class="t-body-sm muted">{choice.text}</span>
            </span>
          </label>
        {/each}
      </div>
    </fieldset>

    <div class="submit">
      {#if $message}
        <Alert tone="error">{$message}</Alert>
      {/if}
      <Button type="submit">{$submitting ? "Iniciando…" : "Iniciar simulación"}</Button>
      <p class="t-body-sm muted">Puede cerrar la página; el progreso queda en Simulaciones.</p>
    </div>
  </form>

  <section aria-labelledby="estimate-title" aria-live="polite" class="panel estimate">
    <header class="estimate-head">
      <h2 id="estimate-title" class="t-label-md">Estimado</h2>
      {#if estimate.state === "loading"}
        <p class="t-body-sm muted calculating"><DotSpinner /> Calculando…</p>
      {/if}
    </header>

    {#if estimate.state === "incomplete"}
      <p class="t-body-sm muted">
        Cuando los datos del sismo estén completos verá aquí cuándo llegaría la ola a cada puerto.
      </p>
    {:else if shown && firstArrival}
      <div class="result" class:stale>
        {#key `${firstArrival.port}-${firstArrival.minutes}`}
          <p class="t-body-md swap">
            Primera llegada: <strong class="num">{firstArrival.port}</strong> en
            <strong class="num">{formatDuration(firstArrival.minutes)}</strong>
          </p>
        {/key}
        {#if shown.preview.calculation.tsunami_warning}
          <p class="t-body-sm muted warning">{shown.preview.calculation.tsunami_warning}</p>
        {/if}
        <div class="arrival-list">
          <ArrivalTable travelTimes={shown.preview.travel_times} origin={shown.input.origin} limit={5} />
        </div>
        <SourceDetails calculation={shown.preview.calculation} />
      </div>
    {:else if estimate.state === "loading"}
      <div class="skeleton" aria-hidden="true">
        <div class="bar wide-bar"></div>
        <div class="bar tall-bar"></div>
      </div>
    {/if}

    {#if estimate.state === "error"}
      <Alert tone="error">
        No se pudo calcular el estimado.
        <button type="button" class="retry" onclick={() => retry++}>Reintentar</button>
      </Alert>
    {/if}
  </section>
</div>

<style>
  .stage {
    display: flex;
    flex-direction: column;
  }

  .stage :global(.map) {
    height: 42dvh;
    flex: none;
  }

  .panel {
    display: flex;
    flex-direction: column;
    gap: 24px;
    padding: 24px 16px;
    border-bottom: 1px solid var(--border-faint);
    background: var(--surface);
  }

  .head {
    display: flex;
    flex-direction: column;
    gap: 4px;
  }

  .muted {
    color: var(--ink-alpha-64);
  }

  .group {
    display: flex;
    flex-direction: column;
    gap: 20px;
    min-width: 0;
  }

  .legend {
    margin-bottom: 4px;
    color: var(--ink-alpha-64);
    letter-spacing: 0.04em;
    text-transform: uppercase;
  }

  /* A short value gets a short box, so its width says what fits. */
  .short {
    max-width: 10rem;
  }

  .model-error {
    color: var(--danger);
    font-weight: 450;
  }

  .models {
    display: flex;
    flex-direction: column;
    gap: 8px;
  }

  .choice {
    display: flex;
    align-items: flex-start;
    gap: 12px;
    padding: 12px 14px;
    border: 1px solid var(--border-faint);
    border-radius: 8px;
    cursor: pointer;
  }

  .choice:has(input:checked) {
    border-color: var(--tide-100);
    background: color-mix(in srgb, var(--tide-100) 5%, transparent);
  }

  .choice input {
    margin-top: 3px;
    accent-color: var(--tide-100);
  }

  .choice-text {
    display: flex;
    flex-direction: column;
    gap: 2px;
  }

  .submit {
    display: flex;
    flex-direction: column;
    align-items: flex-start;
    gap: 10px;
  }

  .estimate {
    gap: 12px;
  }

  .estimate-head {
    display: flex;
    align-items: center;
    justify-content: space-between;
    gap: 12px;
  }

  .calculating {
    display: flex;
    align-items: center;
    gap: 8px;
  }

  .result {
    transition: opacity 0.2s;
  }

  .result.stale {
    opacity: 0.6;
  }

  .swap {
    animation: swap-in 0.2s ease-out;
  }

  .warning {
    margin-top: 4px;
  }

  .warning::first-letter {
    text-transform: uppercase;
  }

  .arrival-list {
    margin-top: 12px;
  }

  .skeleton {
    display: flex;
    flex-direction: column;
    gap: 8px;
  }

  .bar {
    height: 20px;
    border-radius: 6px;
    background: linear-gradient(90deg, var(--ink-alpha-4) 40%, var(--ink-alpha-7) 50%, var(--ink-alpha-4) 60%);
    background-size: 200% 100%;
    animation: shimmer 1.6s linear infinite;
  }

  .wide-bar {
    width: 75%;
  }

  .tall-bar {
    height: 96px;
  }

  .retry {
    color: var(--tide-ink);
    font-weight: 450;
  }

  .retry:hover {
    text-decoration: underline;
  }

  @keyframes swap-in {
    from {
      opacity: 0;
      filter: blur(2px);
      transform: translateX(10px);
    }
  }

  @keyframes shimmer {
    from {
      background-position-x: 100%;
    }

    to {
      background-position-x: -100%;
    }
  }

  @media (prefers-reduced-motion: reduce) {
    .bar {
      animation: none;
    }
  }

  @media (min-width: 640px) {
    .panel {
      padding-inline: 32px;
    }
  }

  /* The map fills the stage and the two panels float over it. */
  @media (min-width: 996px) {
    .stage {
      position: relative;
      height: 100%;
    }

    .stage :global(.map) {
      position: absolute;
      inset: 0;
      height: auto;
    }

    .panel {
      position: absolute;
      z-index: 2;
      overflow-y: auto;
      overscroll-behavior: contain;
      padding: 24px;
      border: 0;
      border-radius: 12px;
      box-shadow: var(--float-shadow);
    }

    .config {
      top: 16px;
      bottom: 16px;
      left: 16px;
      width: 400px;
      padding-bottom: 0;
    }

    /* The form scrolls inside the card, so the button stays in reach at its foot. */
    .submit {
      position: sticky;
      bottom: 0;
      margin-inline: -24px;
      padding: 16px 24px 20px;
      border-top: 1px solid var(--border-faint);
      background: var(--surface);
    }

    /* Below the map's zoom buttons, which sit in the top right corner. */
    .estimate {
      right: 16px;
      bottom: 16px;
      width: 400px;
      max-height: calc(100% - 152px);
    }
  }
</style>
