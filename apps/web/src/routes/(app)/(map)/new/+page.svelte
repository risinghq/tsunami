<script lang="ts">
  import { onDestroy, tick, untrack } from "svelte";
  import { superForm } from "sveltekit-superforms";
  import { zod4Client } from "sveltekit-superforms/adapters";

  import { formatDuration, portArrivals } from "#lib/arrivals.js";
  import { coastById, COASTS, terrainText } from "#lib/coasts.js";
  import ArrivalTable from "#lib/components/ArrivalTable.svelte";
  import type { Corner } from "#lib/forecast-grid.js";
  import SourceDetails from "#lib/components/SourceDetails.svelte";
  import Alert from "#lib/components/ui/Alert.svelte";
  import Button from "#lib/components/ui/Button.svelte";
  import ChoiceCards from "#lib/components/ui/ChoiceCards.svelte";
  import DotSpinner from "#lib/components/ui/DotSpinner.svelte";
  import ErrorSummary from "#lib/components/ui/ErrorSummary.svelte";
  import Field from "#lib/components/ui/Field.svelte";
  import { parseDecimal } from "#lib/decimal.js";
  import { type Estimate, isStale, requestEstimate, shownResult } from "#lib/estimate.js";
  import { getMapStage } from "#lib/map-stage.svelte.js";
  import {
    type EarthquakeForm,
    earthquakeSchema,
    MAX_POINTS,
    type Point,
    pointSchema,
  } from "#lib/schema/earthquake.js";
  import type { Model } from "#lib/schema/model.js";
  import { simulationSchema } from "#lib/schema/simulation.js";
  import { mapPoints, STATIONS } from "#lib/stations.js";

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
    { value: "legacy", title: "DHN", text: "El procedimiento de la DHN. Tarda unos 15 minutos y suma los informes en PDF." },
  ];

  const ERROR_ORDER = [
    ...FIELDS.map((f) => ({ key: f.key, id: f.key })),
    { key: "datetime", id: "datetime" },
    { key: "model", id: "model-forecast" },
    { key: "coast", id: "coast" },
    // Every coast offers DeltaDTM.
    { key: "terrain", id: "terrain-deltadtm" },
  ] as const;

  const coast = $derived(coastById($form.coast));
  const terrainChoices = $derived(
    (coast?.terrains ?? []).map((id) => {
      const { name, summary: text } = terrainText(id);
      return { value: id, title: name, text };
    }),
  );

  function chooseCoast(id: string | null) {
    $form.coast = id;
    $form.terrain = coastById(id)?.terrains[0] ?? null;
  }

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

  // Each point row keeps what the person typed, like the fields above, and the form the parsed
  // values. `picking` names the row the next tap on the map places, instead of the epicentre.
  type PointText = { name: string; lat: string; lon: string };
  let pointText = $state<PointText[]>(
    untrack(() => ($form.points ?? []).map((p) => ({ name: p.name, lat: asText(p.lat), lon: asText(p.lon) }))),
  );
  let picking = $state<number | null>(null);

  const COORDS = [
    { key: "lat", label: "Latitud" },
    { key: "lon", label: "Longitud" },
  ] as const;

  function syncPoints() {
    $form.points = pointText.map((p) => ({
      name: p.name,
      lat: parseDecimal(p.lat, { hemisphere: true }) ?? null,
      lon: parseDecimal(p.lon, { hemisphere: true }) ?? null,
    })) as Point[];
  }

  async function addPoint() {
    pointText.push({ name: "", lat: "", lon: "" });
    syncPoints();
    await tick();
    document.getElementById(`point-${pointText.length - 1}-name`)?.focus();
  }

  async function removePoint(index: number) {
    pointText.splice(index, 1);
    if (picking === index) picking = null;
    else if (picking !== null && picking > index) picking--;
    syncPoints();
    // Row errors are keyed by index, so after a removal they would sit on the wrong rows.
    $errors.points = undefined;
    await tick();
    document.getElementById("add-point")?.focus();
  }

  function place(point: Corner) {
    if (picking === null) {
      placeLat(point.lat);
      placeLon(point.lon);
      return;
    }
    const row = pointText[picking];
    if (row) {
      row.lat = point.lat.toFixed(4);
      row.lon = point.lon.toFixed(4);
      syncPoints();
    }
    picking = null;
  }

  // The form offers no sixth row, so only the rows' own errors can show.
  const pointError = (index: number, key: keyof Point) =>
    ($errors.points as Record<number, Partial<Record<keyof Point, string[]>>> | undefined)?.[index]?.[key];

  const pointProblems = $derived(
    pointText.flatMap((_, i) =>
      (["name", "lat", "lon"] as const).flatMap((key) => {
        const first = pointError(i, key)?.[0];
        return first ? [{ id: `point-${i}-${key}`, text: first }] : [];
      }),
    ),
  );

  const problems = $derived([
    ...ERROR_ORDER.flatMap(({ key, id }) => {
      const error = $errors[key];
      const first = Array.isArray(error) ? error[0] : error;
      return first ? [{ id, text: first }] : [];
    }),
    ...pointProblems,
  ]);

  // A row still being typed must not blank the estimate, so it asks with the complete points
  // only, and without them when two share a name.
  const validPoints = $derived(($form.points ?? []).filter((p) => pointSchema.safeParse(p).success));
  const estimable = $derived(
    earthquakeSchema.safeParse({ ...$form, points: validPoints }).data ??
      earthquakeSchema.safeParse({ ...$form, points: [] }).data ??
      null,
  );
  const pointsOnMap = $derived(
    mapPoints(validPoints.map((p) => ({ name: p.name.trim(), lat: p.lat, lon: p.lon }))),
  );

  // A string, so a change of model alone leaves it equal and asks for no new estimate.
  const quakeKey = $derived(JSON.stringify(estimable));
  const quake = $derived(JSON.parse(quakeKey) as EarthquakeForm | null);

  // A complete form asks for an estimate at once, so the first paint already shows the
  // skeleton instead of the hint, and the bottom-anchored card does not grow under the reader.
  let estimate = $state<Estimate>(
    untrack(() => quake) ? { state: "loading", last: null } : { state: "incomplete" },
  );
  let retry = $state(0);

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

  onDestroy(
    getMapStage().show({
      get view() {
        return {
          lat: $form.latitude,
          lon: $form.longitude,
          faultCorners,
          points: pointsOnMap,
          interactive: true,
          zoom: 4,
          onplace: place,
        };
      },
      left: config,
      right: estimatePanel,
    }),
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

{#snippet config()}
  <!-- The handler only reacts to keys pressed inside the form's own inputs. -->
  <!-- svelte-ignore a11y_no_noninteractive_element_interactions -->
  <form method="POST" use:enhance onkeydown={onKeydown} novalidate class="config">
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
      <ChoiceCards name="model" choices={MODEL_CHOICES} bind:value={$form.model} error={$errors.model} />
    </fieldset>

    {#if $form.model === "forecast"}
      <fieldset class="group">
        <legend class="t-label-sm legend">Inundación (opcional)</legend>
        <p class="t-body-sm muted">
          Elija una costa para ver hasta dónde entraría el agua. La simulación tarda entonces más de una hora.
        </p>
        <Field id="coast" label="Costa" error={$errors.coast}>
          {#snippet children(props)}
            <select {...props} bind:value={() => $form.coast, chooseCoast} class="control">
              <option value={null}>Ninguna</option>
              {#each COASTS as option (option.id)}
                <option value={option.id}>{option.name}</option>
              {/each}
            </select>
          {/snippet}
        </Field>
        {#if coast}
          <fieldset class="terrain">
            <legend class="t-label-md">Modelo de elevación del terreno</legend>
            <ChoiceCards
              name="terrain"
              choices={terrainChoices}
              bind:value={$form.terrain}
              error={$errors.terrain}
            />
            <p class="t-body-sm muted">
              <a href="/docs/modelos#elevacion">En qué se diferencian</a>
            </p>
          </fieldset>
        {/if}
      </fieldset>
    {/if}

    <fieldset class="group">
      <legend class="t-label-sm legend">Puntos propios (opcional)</legend>
      <p class="t-body-sm muted">
        Además de los {STATIONS.length} puertos, puede pedir la llegada de la ola en hasta {MAX_POINTS} lugares
        frente a la costa peruana. <a href="/docs/datos-del-sismo#puntos-propios">Cómo funcionan</a>
      </p>
      {#if $form.model === "legacy" && pointText.length > 0}
        <p class="t-body-sm note">El modelo DHN da solo la hora de llegada en sus puntos, sin mareograma.</p>
      {/if}
      {#each pointText as row, i (i)}
        <fieldset class="point" class:picking={picking === i}>
          <legend class="t-label-md">Punto {i + 1}</legend>
          <Field id="point-{i}-name" label="Nombre" error={pointError(i, "name")}>
            {#snippet children(props)}
              <input
                {...props}
                type="text"
                autocomplete="off"
                maxlength="40"
                bind:value={row.name}
                oninput={syncPoints}
                class="control"
              />
            {/snippet}
          </Field>
          <div class="coords">
            {#each COORDS as coord (coord.key)}
              <Field id="point-{i}-{coord.key}" label={coord.label} error={pointError(i, coord.key)}>
                {#snippet children(props)}
                  <input
                    {...props}
                    type="text"
                    inputmode="text"
                    autocomplete="off"
                    spellcheck="false"
                    bind:value={row[coord.key]}
                    oninput={syncPoints}
                    class="control num"
                  />
                {/snippet}
              </Field>
            {/each}
          </div>
          <div class="point-actions">
            <Button
              type="button"
              variant="secondary"
              aria-pressed={picking === i}
              onclick={() => (picking = picking === i ? null : i)}
            >
              {picking === i ? "Toque el mapa…" : "Elegir en el mapa"}
            </Button>
            <Button type="button" variant="tertiary" onclick={() => removePoint(i)}>Quitar</Button>
          </div>
        </fieldset>
      {/each}
      {#if pointText.length < MAX_POINTS}
        <div>
          <Button id="add-point" type="button" variant="secondary" onclick={addPoint}>Agregar punto</Button>
        </div>
      {/if}
    </fieldset>

    <div class="submit">
      {#if $message}
        <Alert tone="error">{$message}</Alert>
      {/if}
      <Button type="submit">{$submitting ? "Iniciando…" : "Iniciar simulación"}</Button>
    </div>
  </form>
{/snippet}

{#snippet estimatePanel()}
  <section aria-labelledby="estimate-title" aria-live="polite" class="estimate">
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

    <p class="t-body-sm muted">
      Cubre los {STATIONS.length} puertos con mareógrafo de la costa peruana, en blanco en el mapa, y sus
      puntos propios, en color. <a href="/docs/resultados#puertos">Ver la lista</a>
    </p>
  </section>
{/snippet}

<style>
  .config,
  .estimate {
    display: flex;
    flex-direction: column;
    gap: 24px;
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

  .terrain {
    display: flex;
    flex-direction: column;
    gap: 8px;
    min-width: 0;
  }

  .terrain legend {
    margin-bottom: 8px;
  }

  .submit {
    display: flex;
    flex-direction: column;
    align-items: flex-start;
    gap: 10px;
  }

  .note {
    padding: 10px 12px;
    border-radius: 8px;
    background: var(--ink-alpha-4);
  }

  .point {
    display: flex;
    flex-direction: column;
    gap: 16px;
    min-width: 0;
    padding: 14px;
    border: 1px solid var(--border-faint);
    border-radius: 8px;
  }

  .point.picking {
    border-color: var(--tide-100);
  }

  .coords {
    display: grid;
    grid-template-columns: 1fr 1fr;
    gap: 12px;
  }

  .point-actions {
    display: flex;
    flex-wrap: wrap;
    gap: 8px;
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

  /* The skeleton and the result share one height, so the card keeps its size when the
     estimate lands; the card is anchored at the bottom and would otherwise grow upward. */
  .result,
  .skeleton {
    min-height: 376px;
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

  /* The form scrolls inside its card, so the button stays in reach at its foot. The negative
     margins take the card's padding, so the bar meets the card's edges. */
  @media (min-width: 996px) {
    .submit {
      position: sticky;
      bottom: -24px;
      margin: 0 -24px -24px;
      padding: 16px 24px 20px;
      border-top: 1px solid var(--border-faint);
      background: var(--surface);
    }
  }
</style>
