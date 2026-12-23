<script lang="ts">
  import { goto } from "$app/navigation";
  import { Command, Dialog } from "bits-ui";

  import { type DocEntry, searchDocs } from "#lib/docs-search.js";

  let open = $state(false);
  let query = $state("");
  let entries: DocEntry[] = $state.raw([]);
  let failed = $state(false);

  const hits = $derived(searchDocs(entries, query));

  // The index loads with the first search, not with every page.
  async function load() {
    if (entries.length > 0) return;
    failed = false;
    try {
      const response = await fetch("/docs/search.json");
      if (!response.ok) throw new Error(`search index: ${response.status}`);
      entries = (await response.json()) as DocEntry[];
    } catch {
      failed = true;
    }
  }

  function change(next: boolean) {
    open = next;
    if (next) void load();
    else query = "";
  }

  function onkeydown(event: KeyboardEvent) {
    if (event.key.toLowerCase() !== "k" || !(event.ctrlKey || event.metaKey)) return;
    event.preventDefault();
    change(!open);
  }

  async function visit(href: string) {
    change(false);
    await goto(href);
  }
</script>

<svelte:window {onkeydown} />

{#snippet glass()}
  <svg viewBox="0 0 20 20" width="16" height="16" fill="none" stroke="currentColor" stroke-width="1.5" aria-hidden="true">
    <circle cx="9" cy="9" r="5.25" />
    <path d="m13 13 3.5 3.5" stroke-linecap="round" />
  </svg>
{/snippet}

<Dialog.Root bind:open={() => open, change}>
  <Dialog.Trigger class="docs-search-trigger t-label-md" aria-label="Buscar en la guía">
    {@render glass()}
    <span class="docs-search-label">Buscar en la guía</span>
    <kbd>Ctrl K</kbd>
  </Dialog.Trigger>
  <Dialog.Portal>
    <Dialog.Overlay class="docs-search-overlay" />
    <Dialog.Content class="docs-search">
      <Dialog.Title class="sr-only">Buscar en la guía</Dialog.Title>
      <Command.Root shouldFilter={false} loop label="Buscar en la guía">
        <div class="docs-search-field">
          {@render glass()}
          <Command.Input bind:value={query} placeholder="Falla, mareograma, inundación…" />
          <Dialog.Close class="docs-search-close t-label-md">Cerrar</Dialog.Close>
        </div>
        <Command.List class="docs-search-list">
          {#each hits as hit (hit.href)}
            <Command.Item value={hit.href} onSelect={() => visit(hit.href)} class="docs-search-hit">
              <span class="t-label-md">{hit.heading || hit.page}</span>
              {#if hit.heading}<span class="t-body-sm docs-search-page">{hit.page}</span>{/if}
              <span class="t-body-sm docs-search-excerpt">{hit.excerpt}</span>
            </Command.Item>
          {/each}
        </Command.List>
        {#if failed}
          <p class="docs-search-note t-body-sm" role="alert">
            No se pudo cargar el buscador. <button type="button" onclick={load}>Intentar de nuevo</button>
          </p>
        {:else if query.trim() && entries.length > 0 && hits.length === 0}
          <p class="docs-search-note t-body-sm" role="status">Nada en la guía habla de «{query.trim()}».</p>
        {/if}
      </Command.Root>
    </Dialog.Content>
  </Dialog.Portal>
</Dialog.Root>

<!-- Global because the dialog renders in a portal, outside this component's scope. -->
<style>
  :global(.docs-search-trigger) {
    display: flex;
    min-width: 44px;
    min-height: 44px;
    align-items: center;
    justify-content: center;
    gap: 8px;
    border-radius: 10px;
    color: var(--ink-alpha-64);
    transition: border-color 0.15s;
  }

  :global(.docs-search-trigger > :is(.docs-search-label, kbd)) {
    display: none;
  }

  @media (min-width: 768px) {
    :global(.docs-search-trigger) {
      width: min(100%, 420px);
      min-height: 36px;
      justify-content: flex-start;
      border: 1px solid var(--control-border);
      padding-inline: 12px;
      background: var(--surface);
    }

    :global(.docs-search-trigger:hover) {
      border-color: var(--control-border-hover);
    }

    :global(.docs-search-trigger > :is(.docs-search-label, kbd)) {
      display: inline;
    }

    :global(.docs-search-trigger kbd) {
      margin-left: auto;
      font-family: var(--font-mono);
      font-size: 12px;
    }
  }

  :global(.docs-search-overlay) {
    position: fixed;
    inset: 0;
    z-index: 119;
    background: #0006;
  }

  :global(.docs-search) {
    position: fixed;
    top: min(12dvh, 120px);
    left: 50%;
    z-index: 120;
    width: min(100% - 24px, 620px);
    overflow: hidden;
    border-radius: 12px;
    background: var(--surface);
    box-shadow: var(--float-shadow);
    transform: translateX(-50%);
  }

  .docs-search-field {
    display: flex;
    align-items: center;
    gap: 10px;
    padding-inline: 16px 8px;
    color: var(--ink-alpha-64);
  }

  .docs-search-field :global(input) {
    flex: 1;
    min-width: 0;
    height: 56px;
    outline: none;
    background: none;
    color: var(--ink);
    font-size: 16px;
  }

  .docs-search-field :global(input::placeholder) {
    color: var(--ink-alpha-64);
  }

  :global(.docs-search-close) {
    min-height: 44px;
    border-radius: 8px;
    padding-inline: 10px;
  }

  :global(.docs-search-close:hover) {
    background: var(--ink-alpha-4);
    color: var(--ink);
  }

  :global(.docs-search-list) {
    max-height: min(60dvh, 520px);
    overflow-y: auto;
  }

  :global(.docs-search-list:has(.docs-search-hit)) {
    border-top: 1px solid var(--border-faint);
    padding: 6px;
  }

  :global(.docs-search-hit) {
    display: flex;
    flex-wrap: wrap;
    align-items: baseline;
    gap: 2px 8px;
    border-radius: 8px;
    padding: 10px;
    cursor: pointer;
    scroll-margin: 6px;
  }

  :global(.docs-search-hit[data-selected]) {
    background: var(--ink-alpha-4);
  }

  .docs-search-page,
  .docs-search-excerpt,
  .docs-search-note {
    color: var(--ink-alpha-64);
  }

  .docs-search-excerpt {
    width: 100%;
  }

  .docs-search-note {
    border-top: 1px solid var(--border-faint);
    padding: 20px 16px;
  }

  .docs-search-note button {
    color: var(--tide-ink);
    text-decoration: underline;
  }
</style>
