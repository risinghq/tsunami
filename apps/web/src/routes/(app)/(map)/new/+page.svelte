<script lang="ts">
  import { onDestroy, tick, untrack } from "svelte";
  import { superForm } from "sveltekit-superforms";
  import { zod4Client } from "sveltekit-superforms/adapters";

  import { coastById, terrainText } from "#lib/coasts.js";
  import EstimatePanel from "#lib/components/new-run/EstimatePanel.svelte";
  import PointsEditor from "#lib/components/new-run/PointsEditor.svelte";
  import Alert from "#lib/components/ui/Alert.svelte";
  import Button from "#lib/components/ui/Button.svelte";
  import ChoiceCards from "#lib/components/ui/ChoiceCards.svelte";
  import ErrorSummary from "#lib/components/ui/ErrorSummary.svelte";
  import Field from "#lib/components/ui/Field.svelte";
  import FieldGroup from "#lib/components/ui/FieldGroup.svelte";
  import { decimalText, parseDecimal } from "#lib/decimal.js";
  import { EstimateView } from "#lib/estimate-view.svelte.js";
  import type { Corner } from "#lib/forecast-grid.js";
  import { getMapStage } from "#lib/map-stage.svelte.js";
  import {
    COAST_CHOICES,
    completePoints,
    completeQuake,
    DATUM_CHOICES,
    formProblems,
    MODEL_CHOICES,
    NO_COAST,
    NUMBER_FIELDS,
    type NumberKey,
    type PointErrors,
  } from "#lib/new-run.js";
  import { PointRows } from "#lib/point-rows.svelte.js";
  import type { Point } from "#lib/schema/earthquake.js";
  import { simulationSchema } from "#lib/schema/simulation.js";
  import { mapPoints } from "#lib/stations.js";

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

  const wait = $derived.by(() => {
    if ($form.model === "legacy") return "Tarda unos 15 minutos.";
    return $form.coast ? "Tarda de una a tres horas." : "Tarda unos minutos.";
  });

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

  let text = $state(
    untrack(() => ({
      magnitude: decimalText($form.magnitude),
      depth: decimalText($form.depth),
      latitude: decimalText($form.latitude),
      longitude: decimalText($form.longitude),
    })),
  );

  function setNumber(key: NumberKey, value: number | null) {
    ($form as Record<NumberKey, number | null>)[key] = value;
  }

  const points = new PointRows(
    untrack(() => $form.points ?? []),
    (parsed) => {
      $form.points = parsed as Point[];
    },
  );

  // A tap on the map places the picked point, or else the epicentre and its typed coordinates.
  function place(at: Corner) {
    if (points.place(at)) return;
    setNumber("latitude", at.lat);
    setNumber("longitude", at.lon);
    text.latitude = decimalText(at.lat);
    text.longitude = decimalText(at.lon);
  }

  const pointErrors = $derived($errors.points as PointErrors | undefined);
  const problems = $derived(formProblems({ ...$errors, points: pointErrors }, points.rows.length));

  const quake = $derived(completeQuake($form));
  const estimate = new EstimateView(() => quake);
  const pointsOnMap = $derived(
    mapPoints(
      completePoints($form.points ?? []).map(({ name, lat, lon }) => ({ name: name.trim(), lat, lon })),
    ),
  );

  onDestroy(
    getMapStage().show({
      get view() {
        return {
          lat: $form.latitude,
          lon: $form.longitude,
          faultCorners: estimate.faultCorners,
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

    <FieldGroup legend="Sismo">
      {#each NUMBER_FIELDS as { key, label, hint, hemisphere } (key)}
        <Field id={key} {label} {hint} error={$errors[key]}>
          {#snippet children(props)}
            <input
              {...props}
              type="text"
              inputmode={hemisphere ? "text" : "decimal"}
              autocomplete="off"
              spellcheck="false"
              bind:value={text[key]}
              oninput={() => setNumber(key, parseDecimal(text[key], { hemisphere }) ?? null)}
              class="control num"
              class:short={!hemisphere}
            />
          {/snippet}
        </Field>
      {/each}
      <Field id="datetime" label="Fecha y hora del sismo (UTC)" error={$errors.datetime}>
        {#snippet children(props)}
          <input {...props} type="datetime-local" bind:value={$form.datetime} class="control num" />
        {/snippet}
      </Field>
    </FieldGroup>

    <FieldGroup legend="Modelo">
      <ChoiceCards name="model" choices={MODEL_CHOICES} bind:value={$form.model} error={$errors.model} />
    </FieldGroup>

    {#if $form.model === "forecast"}
      <FieldGroup legend="Inundación">
        <p class="t-body-sm muted">
          Elija una costa si quiere ver hasta dónde entraría el agua. Con ella la simulación tarda de una a tres
          horas.
        </p>
        <ChoiceCards
          name="coast"
          choices={COAST_CHOICES}
          bind:value={() => $form.coast ?? NO_COAST, (id) => chooseCoast(id === NO_COAST ? null : id)}
          error={$errors.coast}
        />
        {#if coast}
          <fieldset class="choice">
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
          <fieldset class="choice">
            <legend class="t-label-md">Nivel del mar al llegar la ola</legend>
            <ChoiceCards
              name="datum"
              choices={DATUM_CHOICES}
              bind:value={$form.datum}
              error={$errors.datum}
            />
          </fieldset>
        {/if}
      </FieldGroup>
    {/if}

    <PointsEditor
      {points}
      errors={pointErrors}
      arrivalOnly={$form.model === "legacy"}
      onremove={() => ($errors.points = undefined)}
    />

    <div class="submit">
      {#if $message}
        <Alert tone="error">{$message}</Alert>
      {/if}
      <div class="start">
        <Button type="submit">{$submitting ? "Iniciando…" : "Iniciar simulación"}</Button>
        <p class="t-body-sm muted">{wait} Puede cerrar la página: el resultado queda en Simulaciones.</p>
      </div>
    </div>
  </form>
{/snippet}

{#snippet estimatePanel()}
  <EstimatePanel {estimate} />
{/snippet}

<style>
  .config {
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

  /* A short value gets a short box, so its width says what fits. */
  .short {
    max-width: 10rem;
  }

  .choice {
    display: flex;
    flex-direction: column;
    gap: 8px;
    min-width: 0;
  }

  .choice legend {
    margin-bottom: 8px;
  }

  .submit {
    display: flex;
    flex-direction: column;
    align-items: flex-start;
    gap: 10px;
  }

  .start {
    display: flex;
    align-items: center;
    gap: 16px;
  }

  .start :global(button) {
    flex: none;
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
