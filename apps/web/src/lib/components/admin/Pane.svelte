<script lang="ts">
  import type { Snippet } from "svelte";

  let {
    id,
    title,
    actions,
    children,
  }: { id: string; title: string; actions?: Snippet; children: Snippet } = $props();
</script>

<section aria-labelledby={id} class="pane">
  <div class="pane-head gutter">
    <h2 {id} class="t-mono-xs heading">{title}</h2>
    {@render actions?.()}
  </div>
  <div class="pane-body">{@render children()}</div>
</section>

<style>
  .pane-head {
    display: flex;
    min-height: 56px;
    align-items: center;
    justify-content: space-between;
    gap: 12px;
    border-bottom: 1px solid var(--border-faint);
  }

  .heading {
    color: var(--ink);
    text-transform: uppercase;
  }

  /* On a wide screen the panes sit side by side, each scrolling inside the window. */
  @media (min-width: 996px) {
    .pane {
      display: flex;
      min-height: 0;
      flex-direction: column;
    }

    .pane:not(:first-child) {
      border-left: 1px solid var(--border-faint);
    }

    .pane-body {
      min-height: 0;
      flex: 1;
      overflow-y: auto;
      overscroll-behavior: contain;
    }
  }
</style>
