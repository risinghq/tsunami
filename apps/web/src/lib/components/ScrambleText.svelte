<script lang="ts">
  import { scrambleFrame } from "#lib/scramble.js";
  import { prefersReducedMotion } from "#lib/visible.js";

  /** A label that resolves out of noise each time it changes. The first text shows as is. */
  let { text }: { text: string } = $props();

  const STEPS = 30;
  const STEP_MS = 20;

  let step = $state<number | null>(null);
  let seed = 0;
  let mounted = false;

  const shown = $derived(step === null ? text : scrambleFrame(text, step / STEPS, seed));

  $effect(() => {
    void text;
    if (!mounted) {
      mounted = true;
      return;
    }
    if (prefersReducedMotion()) return;
    seed += 1;
    step = 0;
    const timer = setInterval(() => {
      step = step === null || step + 1 >= STEPS ? null : step + 1;
      if (step === null) clearInterval(timer);
    }, STEP_MS);
    return () => {
      clearInterval(timer);
      step = null;
    };
  });
</script>

<span class="sr-only">{text}</span><span aria-hidden="true">{shown}</span>
