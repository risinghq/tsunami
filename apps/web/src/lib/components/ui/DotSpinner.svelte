<script lang="ts">
  /** The perimeter of a 4 x 4 grid in spinner pixels, clockwise from the top left. */
  const dots = [
    [3, 3],
    [7, 3],
    [11, 3],
    [15, 3],
    [15, 7],
    [15, 11],
    [15, 15],
    [11, 15],
    [7, 15],
    [3, 15],
    [3, 11],
    [3, 7],
  ];

  const cycle = 0.78;
  /** Each dot trails the one before it, so a bright head chases its fading tail around the square. A negative delay starts mid-cycle, never blank. */
  const delayOf = (index: number) => `${((index - dots.length) * cycle) / dots.length}s`;
</script>

<span class="spinner" aria-hidden="true">
  {#each dots as dot, index (dot.join())}
    <span class="dot" style:left="{dot[0]}px" style:top="{dot[1]}px" style:animation-delay={delayOf(index)}></span>
  {/each}
</span>

<style>
  .spinner {
    position: relative;
    display: block;
    width: 20px;
    height: 20px;
    min-width: 20px;
  }

  .dot {
    position: absolute;
    width: 2px;
    height: 2px;
    background: var(--tide-100);
    animation: flash 0.78s linear infinite;
  }

  @keyframes flash {
    0% {
      opacity: 1;
    }

    15% {
      opacity: 0.4;
    }

    27% {
      opacity: 0.12;
    }

    38% {
      opacity: 0.04;
    }

    50%,
    100% {
      opacity: 0;
    }
  }

  @media (prefers-reduced-motion: reduce) {
    .dot {
      animation: none;
      opacity: 0.4;
    }
  }
</style>
