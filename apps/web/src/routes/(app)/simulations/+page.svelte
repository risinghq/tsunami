<script lang="ts">
  import { goto, invalidateAll } from "$app/navigation";

  import PageHeader from "#lib/components/PageHeader.svelte";
  import SimulationList from "#lib/components/SimulationList.svelte";
  import Button from "#lib/components/ui/Button.svelte";
  import { isInFlight } from "#lib/simulation-status.js";

  let { data } = $props();

  const watching = $derived(data.simulations.some((sim) => isInFlight(sim.status)));

  $effect(() => {
    if (!watching) return;
    const timer = setInterval(() => void invalidateAll(), 8000);
    return () => clearInterval(timer);
  });

  function onKeydown(event: KeyboardEvent) {
    const target = event.target as HTMLElement;
    const typing = target.closest("input, textarea, select, [contenteditable]");
    if (event.key === "n" && !typing && !event.metaKey && !event.ctrlKey && !event.altKey) {
      void goto("/new");
    }
  }
</script>

<svelte:head><title>Simulaciones · Tsunami</title></svelte:head>
<svelte:window onkeydown={onKeydown} />

<PageHeader compact>
  {#snippet title()}Simulaciones{/snippet}
</PageHeader>

<div class="page-content">
  {#if data.simulations.length === 0}
    <div class="empty gutter">
      <p class="t-h4">Todavía no tiene simulaciones.</p>
      <p class="t-body-md muted">
        Una simulación calcula la altura de la ola y la hora de llegada a cada puerto para un sismo
        que usted define. Está lista en unos minutos y su estado se actualiza en esta lista.
      </p>
      <div class="empty-actions">
        <Button href="/new">Nueva simulación</Button>
        <Button href="/docs/primeros-pasos" variant="tertiary">Cómo empezar</Button>
      </div>
    </div>
  {/if}
  <SimulationList simulations={data.simulations} />

  <p class="t-body-sm muted shortcut gutter">
    Pulse <kbd class="t-mono-xs">N</kbd> para una nueva simulación.
  </p>
</div>

<style>
  .empty {
    display: flex;
    max-width: 560px;
    flex-direction: column;
    gap: 12px;
    padding-block: 64px;
  }

  .empty-actions {
    display: flex;
    flex-wrap: wrap;
    gap: 8px;
    margin-top: 12px;
  }

  .muted {
    color: var(--ink-alpha-64);
  }

  .shortcut {
    display: none;
    margin-top: 16px;
  }

  kbd {
    padding: 2px 6px;
    border: 1px solid var(--border-muted);
    border-radius: 4px;
    background: var(--surface);
    color: var(--ink);
  }

  @media (min-width: 768px) {
    .shortcut {
      display: block;
    }
  }
</style>
