<script lang="ts">
  import type { PresenceTone } from "#lib/worker-presence.js";

  let { tone }: { tone: PresenceTone | "down" } = $props();
</script>

<span class="dot {tone}" aria-hidden="true"></span>

<style>
  .dot {
    display: inline-block;
    width: 8px;
    height: 8px;
    flex-shrink: 0;
    margin-right: 6px;
    border-radius: 50%;
    background: var(--ink-alpha-48);
  }

  .online {
    background: var(--ok);
  }

  .pending {
    background: var(--warn-line);
  }

  .down {
    background: var(--danger);
  }
</style>
