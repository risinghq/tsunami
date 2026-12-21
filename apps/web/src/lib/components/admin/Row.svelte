<script lang="ts">
  import type { Snippet } from "svelte";

  let {
    dimmed = false,
    side,
    children,
  }: { dimmed?: boolean; side?: Snippet; children: Snippet } = $props();
</script>

<li class="row gutter">
  <div class="main" class:dimmed>{@render children()}</div>
  {@render side?.()}
</li>

<style>
  .row {
    display: flex;
    align-items: flex-start;
    gap: 12px;
    padding-block: 12px;
  }

  .row:not(:first-child) {
    border-top: 1px solid var(--border-faint);
  }

  .main {
    display: flex;
    min-width: 0;
    flex: 1;
    flex-direction: column;
    gap: 2px;
  }

  .dimmed {
    opacity: 0.64;
  }
</style>
