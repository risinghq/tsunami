<script lang="ts" module>
  /** A problem names the input it belongs to, so its link moves focus there. */
  export interface Problem {
    id: string;
    text: string;
  }
</script>

<script lang="ts">
  let { problems }: { problems: Problem[] } = $props();

  let box = $state<HTMLElement>();

  /** Called after a failed submit, so a screen reader reads the list and the keyboard starts here. */
  export function focus() {
    box?.focus();
  }
</script>

<!-- Lists every problem of a failed submit above the form; the page title counts them. -->
{#if problems.length}
  <div bind:this={box} tabindex="-1" role="alert" class="summary">
    <h2 class="t-label-md">Hay un problema</h2>
    <ul>
      {#each problems as problem (problem.id)}
        <li><a href="#{problem.id}" class="t-body-sm">{problem.text}</a></li>
      {/each}
    </ul>
  </div>
{/if}

<style>
  .summary {
    padding: 14px 16px;
    border: 2px solid var(--danger);
    border-radius: 8px;
    outline: none;
  }

  .summary:focus-visible {
    box-shadow: 0 0 0 3px var(--ink-alpha-12);
  }

  ul {
    display: flex;
    flex-direction: column;
    gap: 4px;
    margin-top: 6px;
  }

  a {
    color: var(--danger);
    font-weight: 450;
    text-decoration: underline;
    text-underline-offset: 3px;
  }
</style>
