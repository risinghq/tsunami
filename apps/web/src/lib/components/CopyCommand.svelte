<script lang="ts">
  import Button from "#lib/components/ui/Button.svelte";

  let { command }: { command: string } = $props();

  let copied = $state(false);

  async function copy() {
    await navigator.clipboard.writeText(command);
    copied = true;
    setTimeout(() => (copied = false), 2000);
  }
</script>

<div class="setup">
  <pre class="t-mono-xs command">{command}</pre>
  <div class="copy">
    <Button type="button" variant="secondary" onclick={copy}>
      <span class="swap" aria-live="polite">
        <span class:hidden={copied}>Copiar comando</span>
        <span class:hidden={!copied}>Copiado</span>
      </span>
    </Button>
  </div>
</div>

<style>
  .setup {
    display: flex;
    flex-direction: column;
    gap: 8px;
  }

  .command {
    overflow-x: auto;
    padding: 12px;
    border-radius: 8px;
    margin: 0;
    background: var(--ink-alpha-4);
    overflow-wrap: anywhere;
    user-select: all;
    white-space: pre-wrap;
  }

  .copy {
    display: flex;
    justify-content: flex-end;
  }

  .swap {
    display: inline-grid;
  }

  .swap > span {
    grid-area: 1 / 1;
  }

  .hidden {
    visibility: hidden;
  }
</style>
