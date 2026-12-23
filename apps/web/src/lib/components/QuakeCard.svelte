<script lang="ts">
  import { formatDuration } from "#lib/arrivals.js";
  import Button from "#lib/components/ui/Button.svelte";
  import Disclosure from "#lib/components/ui/Disclosure.svelte";
  import type { EstimateView } from "#lib/estimate-view.svelte.js";
  import { type EarthquakeForm, earthquakeParams, earthquakeSchema } from "#lib/schema/earthquake.js";

  let {
    quake,
    estimate,
    signedIn,
    onedit,
  }: {
    quake: EarthquakeForm;
    estimate: EstimateView;
    signedIn: boolean;
    onedit: (change: Partial<EarthquakeForm>) => void;
  } = $props();

  const id = $props.id();
  const issue = $derived(earthquakeSchema.safeParse(quake).error?.issues[0]);
  const warning = $derived(estimate.stale ? undefined : estimate.shown?.preview.calculation.tsunami_warning);

  // The app opens on the same quake, so nobody types it twice; sign-up returns there too.
  const next = $derived(`/new?${earthquakeParams(quake)}`);
  const href = $derived(signedIn ? next : `/signup?redirectTo=${encodeURIComponent(next)}`);

  const FIELDS = [
    { key: "depth", label: "Profundidad", unit: "km", min: 0, max: 700, step: 1 },
    { key: "latitude", label: "Latitud", unit: "°", min: -60, max: 61, step: 0.01 },
    { key: "longitude", label: "Longitud", unit: "°", min: -180, max: 180, step: 0.01 },
  ] as const;
</script>

<section class="card" aria-label="Datos del sismo">
  <div class="field">
    <div class="line">
      <label for="{id}-magnitude" class="t-label-md">Magnitud</label>
      <output for="{id}-magnitude" class="t-label-md num">{quake.magnitude.toFixed(1)} Mw</output>
    </div>
    <input
      id="{id}-magnitude"
      type="range"
      min={6.5}
      max={9.5}
      step={0.1}
      value={quake.magnitude}
      oninput={(event) => onedit({ magnitude: event.currentTarget.valueAsNumber })}
    />
    <div class="line t-body-sm muted num" aria-hidden="true"><span>6.5</span><span>9.5</span></div>
  </div>

  <!-- The map sets the epicentre; these are for a reader who has the exact figures or no pointer. -->
  <Disclosure summary="Profundidad y epicentro" variant="inset">
    <div class="exact">
      {#each FIELDS as field (field.key)}
        <div class="line">
          <label for="{id}-{field.key}" class="t-label-md">{field.label} <span class="muted">({field.unit})</span></label>
          <input
            id="{id}-{field.key}"
            class="control num"
            type="number"
            inputmode="decimal"
            min={field.min}
            max={field.max}
            step={field.step}
            value={Number.isNaN(quake[field.key]) ? "" : quake[field.key]}
            aria-invalid={issue?.path[0] === field.key}
            aria-describedby={issue?.path[0] === field.key ? `${id}-issue` : undefined}
            oninput={(event) => onedit({ [field.key]: event.currentTarget.valueAsNumber })}
          />
        </div>
      {/each}
    </div>
  </Disclosure>

  <div class="answer" aria-live="polite">
    {#if issue}
      <p id="{id}-issue" class="t-body-sm error">{issue.message}</p>
    {:else if estimate.state === "error"}
      <p class="t-body-sm error">
        No se pudo calcular.
        <button type="button" class="retry" onclick={() => estimate.retry()}>Reintentar</button>
      </p>
    {:else}
      <p class="t-body-sm muted">Primera ola</p>
      <p class="t-h5 num" class:stale={estimate.stale}>
        {#if estimate.firstArrival}
          {estimate.firstArrival.port}, {formatDuration(estimate.firstArrival.minutes)}
        {:else}
          Calculando…
        {/if}
      </p>
      {#if warning}<p class="t-body-sm muted">{warning}.</p>{/if}
    {/if}
  </div>

  {#if issue}
    <Button disabled>Simular este sismo</Button>
  {:else}
    <Button {href}>Simular este sismo</Button>
  {/if}
</section>

<style>
  .card {
    display: flex;
    flex-direction: column;
    gap: 12px;
    padding: 24px;
    border-radius: 20px;
    background: color-mix(in srgb, var(--surface) 92%, transparent);
    box-shadow: var(--float-shadow);
    backdrop-filter: blur(4px);
  }

  .field {
    display: flex;
    flex-direction: column;
  }

  .exact {
    display: flex;
    flex-direction: column;
    gap: 12px;
    padding-top: 8px;
  }

  .line {
    display: flex;
    align-items: center;
    justify-content: space-between;
    gap: 12px;
  }

  input[type="range"] {
    width: 100%;
    height: 28px;
    accent-color: var(--tide-100);
  }

  /* 44px to the finger, 28px in the layout. */
  @media (pointer: coarse) {
    input[type="range"] {
      height: 44px;
      margin-block: -8px;
    }
  }

  .control {
    width: 128px;
    text-align: right;
  }

  /* The card floats narrow over the map, with smaller text in its fields. */
  @media (min-width: 996px) {
    .control {
      width: 104px;
    }
  }

  /* The longest answer fits, so the button under it never moves. */
  .answer {
    display: flex;
    min-height: 122px;
    flex-direction: column;
    gap: 4px;
    padding-top: 20px;
    border-top: 1px solid var(--border-faint);
  }

  .stale {
    opacity: 0.5;
  }

  .muted {
    color: var(--ink-alpha-64);
  }

  .error {
    color: var(--danger);
  }

  .retry {
    color: var(--tide-ink);
    font-weight: 450;
  }

  .retry:hover {
    text-decoration: underline;
  }
</style>
