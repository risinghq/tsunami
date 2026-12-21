<script lang="ts">
  import { tick } from "svelte";

  import Button from "#lib/components/ui/Button.svelte";
  import Field from "#lib/components/ui/Field.svelte";
  import FieldGroup from "#lib/components/ui/FieldGroup.svelte";
  import type { PointErrors } from "#lib/new-run.js";
  import type { PointRows } from "#lib/point-rows.svelte.js";
  import { MAX_POINTS } from "#lib/schema/earthquake.js";
  import { STATIONS } from "#lib/stations.js";

  interface Props {
    points: PointRows;
    errors: PointErrors | undefined;
    /** Whether the chosen model gives a point its arrival time only. */
    arrivalOnly: boolean;
    /** Called after a row is gone, when errors keyed by index sit on the wrong rows. */
    onremove: () => void;
  }

  let { points, errors, arrivalOnly, onremove }: Props = $props();

  const COORDS = [
    { key: "lat", label: "Latitud" },
    { key: "lon", label: "Longitud" },
  ] as const;

  async function add() {
    points.add();
    await tick();
    document.getElementById(`point-${points.rows.length - 1}-name`)?.focus();
  }

  async function remove(index: number) {
    points.remove(index);
    onremove();
    await tick();
    document.getElementById("add-point")?.focus();
  }
</script>

<FieldGroup legend="Puntos propios (opcional)">
  <p class="t-body-sm muted">
    Además de los {STATIONS.length} puertos, puede pedir la llegada de la ola en hasta {MAX_POINTS} lugares
    frente a la costa peruana. <a href="/docs/datos-del-sismo#puntos-propios">Cómo funcionan</a>
  </p>
  {#if arrivalOnly && points.rows.length > 0}
    <p class="t-body-sm note">El modelo DHN da solo la hora de llegada en sus puntos, sin mareograma.</p>
  {/if}
  {#each points.rows as row, i (i)}
    {@const picking = points.picking === i}
    <fieldset class="point" class:picking>
      <legend class="t-label-md">Punto {i + 1}</legend>
      <Field id="point-{i}-name" label="Nombre" error={errors?.[i]?.name}>
        {#snippet children(props)}
          <input
            {...props}
            type="text"
            autocomplete="off"
            maxlength="40"
            bind:value={row.name}
            oninput={() => points.sync()}
            class="control"
          />
        {/snippet}
      </Field>
      <div class="coords">
        {#each COORDS as coord (coord.key)}
          <Field id="point-{i}-{coord.key}" label={coord.label} error={errors?.[i]?.[coord.key]}>
            {#snippet children(props)}
              <input
                {...props}
                type="text"
                inputmode="text"
                autocomplete="off"
                spellcheck="false"
                bind:value={row[coord.key]}
                oninput={() => points.sync()}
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
          aria-pressed={picking}
          onclick={() => points.togglePicking(i)}
        >
          {picking ? "Toque el mapa…" : "Elegir en el mapa"}
        </Button>
        <Button type="button" variant="tertiary" onclick={() => remove(i)}>Quitar</Button>
      </div>
    </fieldset>
  {/each}
  {#if points.rows.length < MAX_POINTS}
    <div>
      <Button id="add-point" type="button" variant="secondary" onclick={add}>Agregar punto</Button>
    </div>
  {/if}
</FieldGroup>

<style>
  .muted {
    color: var(--ink-alpha-64);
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
</style>
