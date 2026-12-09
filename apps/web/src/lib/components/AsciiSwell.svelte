<script lang="ts">
  import { onMount } from "svelte";

  import { renderAscii, SWELL_PERIOD, swellAt } from "#lib/ascii.js";
  import { prefersReducedMotion, watchVisible } from "#lib/visible.js";

  let { columns, rows }: { columns: number; rows: number } = $props();

  // The server and a reduced-motion visitor see this frame: the crest high, near the coast.
  const STILL = SWELL_PERIOD * 0.72;
  // Ten frames a second reads as water; more only spends the CPU.
  const FRAME_MS = 100;

  let seconds = $state(STILL);
  let node: HTMLPreElement;

  const text = $derived(renderAscii(swellAt(seconds), columns, rows));

  onMount(() => {
    if (prefersReducedMotion()) return;
    let timer: ReturnType<typeof setInterval> | undefined;
    const stop = () => {
      clearInterval(timer);
      timer = undefined;
    };
    const unwatch = watchVisible(node, (visible) => {
      if (!visible) return stop();
      timer ??= setInterval(() => (seconds += FRAME_MS / 1000), FRAME_MS);
    });
    return () => {
      unwatch();
      stop();
    };
  });
</script>

<pre bind:this={node} class="field" aria-hidden="true">{text}</pre>

<style>
  .field {
    margin: 0;
    color: var(--tide-100);
    font-family: var(--font-mono);
    font-size: 9px;
    line-height: 11px;
    letter-spacing: 0;
    white-space: pre;
    pointer-events: none;
    user-select: none;
  }
</style>
