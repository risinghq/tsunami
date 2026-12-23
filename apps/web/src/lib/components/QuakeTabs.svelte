<script lang="ts" module>
  import type { EarthquakeForm } from "#lib/schema/earthquake.js";

  export interface Preset {
    label: string;
    /** The magnitude, in the mono line beside the label. */
    detail: string;
    values: EarthquakeForm;
  }
</script>

<script lang="ts">
  let {
    presets,
    picked,
    onpick,
  }: {
    presets: Preset[];
    /** The preset on show, or null once its values were changed. */
    picked: number | null;
    onpick: (index: number) => void;
  } = $props();
</script>

<div class="tabs" role="group" aria-label="Sismos de ejemplo">
  {#each presets as preset, i (preset.label)}
    <button type="button" class="tab" aria-pressed={picked === i} onclick={() => onpick(i)}>
      <span class="t-label-md tab-label">{preset.label}</span>
      <span class="t-mono-xs num muted">{preset.detail}</span>
    </button>
  {/each}
</div>

<style>
  .tabs {
    display: grid;
    grid-auto-columns: minmax(max-content, 1fr);
    grid-auto-flow: column;
    border-bottom: 1px solid var(--border-faint);
    overflow-x: auto;
    scrollbar-width: none;
  }

  .tab {
    position: relative;
    display: flex;
    min-height: 64px;
    align-items: center;
    justify-content: space-between;
    gap: 12px;
    padding-inline: 20px;
    text-align: left;
    transition: background-color 0.25s var(--ease-panel);
  }

  .tab + .tab {
    border-left: 1px solid var(--border-faint);
  }

  .tab::before {
    position: absolute;
    inset: auto 0 0;
    height: 2px;
    background: var(--tide-100);
    content: "";
    transform: scaleX(0);
    transform-origin: left;
    transition: transform 0.45s var(--ease-disclosure);
  }

  .tab:hover {
    background: var(--ink-alpha-4);
  }

  .tab[aria-pressed="true"] {
    background: var(--tide-6);
  }

  .tab[aria-pressed="true"]::before {
    transform: none;
  }

  .tab-label {
    white-space: nowrap;
    transition: color 0.2s;
  }

  .tab[aria-pressed="true"] .tab-label {
    color: var(--tide-ink);
  }

  .muted {
    color: var(--ink-alpha-64);
  }
</style>
