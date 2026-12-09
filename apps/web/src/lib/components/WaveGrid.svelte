<script lang="ts">
  import { prefersReducedMotion, watchVisible } from "#lib/visible.js";
  import { WaveGrid } from "#lib/wave-grid.js";

  /** The element whose clicks start a ripple where the pointer is. */
  let { target }: { target?: HTMLElement } = $props();

  let canvas = $state<HTMLCanvasElement>();

  $effect(() => {
    const context = canvas?.getContext("2d");
    if (!canvas || !context) return;
    const grid = new WaveGrid(canvas, context);
    const reduced = prefersReducedMotion();
    const scheme = matchMedia("(prefers-color-scheme: dark)");
    const onScheme = () => grid.readColors();
    scheme.addEventListener("change", onScheme);
    const observer = new ResizeObserver(() => {
      grid.resize();
      if (reduced) grid.drawStill();
      else grid.draw(grid.clock());
    });
    observer.observe(canvas);
    const onPointer = (event: PointerEvent) => grid.spawnAt(event.clientX, event.clientY);

    let unwatch = () => {};
    if (reduced) grid.drawStill();
    else {
      grid.open();
      target?.addEventListener("pointerdown", onPointer);
      unwatch = watchVisible(canvas, (visible) => (visible ? grid.play() : grid.pause()));
    }

    return () => {
      unwatch();
      grid.pause();
      observer.disconnect();
      scheme.removeEventListener("change", onScheme);
      target?.removeEventListener("pointerdown", onPointer);
    };
  });
</script>

<canvas bind:this={canvas} class="grid" aria-hidden="true"></canvas>

<style>
  .grid {
    display: block;
    width: 100%;
    height: 100%;
    pointer-events: none;
    user-select: none;
  }
</style>
