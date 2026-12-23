<script lang="ts" generics="T extends string">
  let {
    options,
    value = $bindable(),
    name,
  }: {
    options: { value: T; label: string }[];
    value: T;
    /** The radio group's form name; unique per page. */
    name: string;
  } = $props();
</script>

<div class="layers" role="radiogroup" aria-label="Capa del mapa">
  {#each options as option (option.value)}
    <label class="layer t-label-md" class:on={value === option.value}>
      <input type="radio" {name} checked={value === option.value} onchange={() => (value = option.value)} />
      {option.label}
    </label>
  {/each}
</div>

<style>
  /* One row that scrolls sideways on a phone instead of wrapping into a staircase. */
  .layers {
    display: flex;
    min-width: 0;
    gap: 2px;
    overflow-x: auto;
    padding: 2px;
    border-radius: 8px;
    background: var(--ink-alpha-4);
    scrollbar-width: none;
  }

  /* Positioned, so the hidden radio stays inside the scroller's clip. */
  .layer {
    position: relative;
    display: flex;
    min-height: 44px;
    flex: 1 0 auto;
    align-items: center;
    justify-content: center;
    padding-inline: 12px;
    border-radius: 6px;
    color: var(--ink-alpha-72);
    white-space: nowrap;
    cursor: pointer;
    transition:
      background-color 150ms,
      color 150ms;
  }

  .layer:hover {
    color: var(--ink);
  }

  .layer.on {
    background: var(--surface);
    box-shadow: var(--segment-shadow);
    color: var(--ink);
  }

  .layer:has(:focus-visible) {
    outline: 2px solid var(--tide-100);
    outline-offset: -2px;
  }

  .layer input {
    position: absolute;
    opacity: 0;
    pointer-events: none;
  }

  @media (min-width: 768px) {
    .layer {
      min-height: 36px;
    }
  }
</style>
