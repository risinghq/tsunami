<script lang="ts">
  import ArrowIcon from "#lib/components/ui/ArrowIcon.svelte";
  import type { DocPage } from "#lib/docs.js";

  let { previous, next }: { previous: DocPage | null; next: DocPage | null } = $props();
</script>

{#if previous || next}
  <nav aria-label="Páginas">
    {#if previous}
      <a href={previous.href}>
        <span class="t-label-xs muted">Anterior</span>
        <span class="t-label-md title"><ArrowIcon class="back" />{previous.title}</span>
      </a>
    {/if}
    {#if next}
      <a href={next.href} class="next">
        <span class="t-label-xs muted">Siguiente</span>
        <span class="t-label-md title">{next.title}<ArrowIcon /></span>
      </a>
    {/if}
  </nav>
{/if}

<style>
  nav {
    display: grid;
    grid-template-columns: 1fr 1fr;
    gap: 12px;
    margin-top: 64px;
  }

  a {
    display: flex;
    flex-direction: column;
    gap: 2px;
    min-width: 0;
    padding: 12px 14px;
    border: 1px solid var(--border-faint);
    border-radius: 12px;
    transition: border-color 150ms var(--ease-disclosure);
  }

  @media (hover: hover) {
    a:hover {
      border-color: var(--control-border);
    }
  }

  .next {
    grid-column: 2;
    text-align: right;
  }

  .muted {
    color: var(--ink-alpha-64);
  }

  /* The arrow stays on the title's first line; a long title wraps beside it. */
  .title {
    display: flex;
    gap: 6px;
    align-items: flex-start;
  }

  .title :global(svg) {
    flex: none;
    width: 16px;
    height: 20px;
  }

  .title :global(.back) {
    transform: scaleX(-1);
  }

  .next .title {
    justify-content: flex-end;
  }
</style>
