<script lang="ts">
  import type { Snippet } from "svelte";

  let {
    dimmed = false,
    side,
    below,
    children,
  }: { dimmed?: boolean; side?: Snippet; below?: Snippet; children: Snippet } = $props();
</script>

<li class="row gutter">
  <div class="main" class:dimmed>{@render children()}</div>
  {@render side?.()}
  {#if below}<div class="below">{@render below()}</div>{/if}
</li>

<style>
  .row {
    display: flex;
    flex-wrap: wrap;
    align-items: flex-start;
    gap: 2px 12px;
    padding-block: 12px;
  }

  .below {
    min-width: 0;
    flex-basis: 100%;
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
