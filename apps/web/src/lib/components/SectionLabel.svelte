<script lang="ts">
  import CornerArcs from "./CornerArcs.svelte";

  let {
    index,
    total,
    title,
    id,
    spaced = false,
  }: { index: number; total: number; title: string; id?: string; spaced?: boolean } = $props();

  const pad = (value: number) => String(value).padStart(2, "0");
</script>

<!-- The landing sets sections apart with an empty stretch, ruled across the
     whole window. Work pages keep their sections close. -->
{#if spaced}
  <div class="spacer" aria-hidden="true"></div>
{/if}
<h2 {id} class="band label t-mono-xs">
  <CornerArcs />
  <span class="marker" aria-hidden="true"></span>
  <span class="text">
    <span class="position" aria-hidden="true">
      [ <span class="index">{pad(index)}</span> / {pad(total)} ] ·
    </span>
    <span class="title">{title}</span>
  </span>
</h2>

<style>
  .spacer {
    position: relative;
    height: 92px;
  }

  .spacer::before,
  .spacer::after {
    position: absolute;
    left: calc(50% - 50vw);
    width: 100vw;
    height: 1px;
    background: var(--border-faint);
    content: "";
  }

  .spacer::before {
    top: -1px;
  }

  .spacer::after {
    bottom: 0;
  }

  .label {
    display: flex;
    align-items: center;
    gap: 16px;
    padding: 24px 16px;
    font-weight: 400;
    user-select: none;
  }

  .marker {
    width: 2px;
    height: 16px;
    background: var(--tide-100);
  }

  .text {
    display: flex;
    min-width: 0;
    align-items: center;
    gap: 12px;
  }

  .position {
    color: var(--ink-alpha-64);
    white-space: nowrap;
  }

  .index {
    color: var(--tide-ink);
  }

  .title {
    color: var(--ink);
    text-transform: uppercase;
  }

  @media (min-width: 640px) {
    .label {
      gap: 40px;
      padding: 32px;
    }
  }

  @media (min-width: 996px) {
    .spacer {
      height: 140px;
    }

    .label {
      padding-block: 44px;
    }
  }
</style>
