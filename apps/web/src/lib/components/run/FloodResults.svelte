<script lang="ts">
  import Figure from "#lib/components/ui/Figure.svelte";
  import { formatDuration } from "#lib/arrivals.js";
  import { coastById, terrainText } from "#lib/coasts.js";
  import type { FloodSummary } from "#lib/forecast.js";
  import { formatHeight, formatMeasure } from "#lib/format.js";

  let { flood }: { flood: FloodSummary } = $props();
</script>

<div>
  <h2 id="flood-title" class="t-label-lg">Inundación en {coastById(flood.coast)?.name ?? flood.coast}</h2>
  <p class="t-body-sm muted">
    Sobre el modelo de elevación
    <a href="/docs/modelos#elevacion" class="link">{terrainText(flood.terrain).name}</a>,
    en las primeras {formatDuration(flood.seconds / 60)} tras el sismo.
    {#if flood.datum === "mhw"}
      El mar parte de la pleamar media, {formatHeight(flood.sea_level)} sobre el nivel medio.
    {:else}
      El mar parte de su nivel medio, sin marea.
    {/if}
</p>
</div>
{#if flood.area > 0}
  <div class="figures">
    <Figure label="Área inundada" value="{formatMeasure(flood.area)} km²" />
    <Figure label="Profundidad máxima" value={formatHeight(flood.deepest)} />
    <Figure label="Alcance desde la orilla" value="{formatMeasure(flood.reach)} km" />
  </div>
{:else}
  <p class="t-body-md">El mar no entra a tierra en esta costa.</p>
{/if}

<style>
  .muted {
    color: var(--ink-alpha-64);
  }

  .link {
    color: var(--tide-ink);
    text-decoration: underline;
    text-underline-offset: 3px;
    text-decoration-color: var(--ink-alpha-48);
  }

  .link:hover {
    text-decoration-color: currentcolor;
  }

  .figures {
    display: flex;
    flex-wrap: wrap;
    gap: 12px;
  }
</style>
