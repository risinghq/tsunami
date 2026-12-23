<script lang="ts">
  import PageHeader from "#lib/components/PageHeader.svelte";
  import SimulationList from "#lib/components/SimulationList.svelte";
  import Button from "#lib/components/ui/Button.svelte";

  let { data } = $props();
</script>

<svelte:head>
  <title>Galería · Tsunami</title>
  <meta
    name="description"
    content="Simulaciones de tsunami que sus autores decidieron publicar: altura de ola y hora de llegada a cada puerto."
  />
</svelte:head>

<PageHeader compact>
  {#snippet title()}Galería{/snippet}
  {#snippet description()}
    Simulaciones terminadas que sus autores hicieron públicas. Cada una muestra el sismo, la altura de la ola y la hora de
    llegada a cada puerto.
  {/snippet}
</PageHeader>

<div class="page-content">
  {#if data.simulations.length === 0}
    <div class="empty gutter">
      <p class="t-body-md muted">Aún no hay simulaciones públicas.</p>
      <p class="t-body-md muted">
        Al terminar una simulación, su autor puede hacerla pública desde la página de resultados.
      </p>
      <div>
        <Button href="/docs/resultados#compartir" variant="tertiary">Cómo compartir una simulación</Button>
      </div>
    </div>
  {:else}
    <SimulationList simulations={data.simulations} showStatus={false} />
  {/if}
</div>

<style>
  .empty {
    display: flex;
    max-width: 560px;
    flex-direction: column;
    gap: 12px;
    padding-block: 64px;
  }

  .muted {
    color: var(--ink-alpha-64);
  }
</style>
