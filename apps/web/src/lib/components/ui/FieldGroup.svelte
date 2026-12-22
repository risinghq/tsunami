<script lang="ts">
  import type { Snippet } from "svelte";

  let { legend, children }: { legend: string; children: Snippet } = $props();
</script>

<!-- One titled section of a form. -->
<fieldset class="group">
  <legend class="t-label-sm legend">{legend}</legend>
  {@render children()}
</fieldset>

<style>
  .group {
    display: flex;
    flex-direction: column;
    gap: 20px;
    min-width: 0;
  }

  .legend {
    /* The fieldset's gap does not reach its legend. */
    margin-bottom: 12px;
    color: var(--ink-alpha-64);
    letter-spacing: 0.04em;
    text-transform: uppercase;
  }
</style>
