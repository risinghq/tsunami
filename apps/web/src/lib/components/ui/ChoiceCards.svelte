<script lang="ts" generics="Value extends string">
  interface Choice {
    value: Value;
    title: string;
    text?: string;
  }

  /**
   * One choice among a few, each with a line that says what it means unless its title says it all.
   * Put it in a fieldset. Choices without a line sit two to a row.
   */
  interface Props {
    /** Names the group; each radio's id is the name, a hyphen and its value. */
    name: string;
    choices: readonly Choice[];
    value: Value | null;
    error?: readonly string[] | undefined;
  }

  let { name, choices, value = $bindable(), error }: Props = $props();
</script>

{#if error?.[0]}
  <p class="t-body-sm error">{error[0]}</p>
{/if}
<div class="choices" class:pairs={choices.every((choice) => !choice.text)}>
  {#each choices as choice (choice.value)}
    <label class="choice">
      <input id="{name}-{choice.value}" type="radio" {name} value={choice.value} bind:group={value} />
      <span class="choice-text">
        <strong class="t-label-md">{choice.title}</strong>
        {#if choice.text}<span class="t-body-sm muted">{choice.text}</span>{/if}
      </span>
    </label>
  {/each}
</div>

<style>
  .error {
    color: var(--danger);
    font-weight: 450;
  }

  .choices {
    display: flex;
    flex-direction: column;
    gap: 8px;
  }

  .choices.pairs {
    display: grid;
    grid-template-columns: 1fr 1fr;
  }

  .choice {
    display: flex;
    align-items: flex-start;
    gap: 12px;
    padding: 12px 14px;
    border: 1px solid var(--border-faint);
    border-radius: 8px;
    cursor: pointer;
  }

  .choice:has(input:checked) {
    border-color: var(--tide-100);
    background: color-mix(in srgb, var(--tide-100) 5%, transparent);
  }

  .choice input {
    margin-top: 3px;
    accent-color: var(--tide-100);
  }

  .choice-text {
    display: flex;
    flex-direction: column;
    gap: 2px;
  }

  .muted {
    color: var(--ink-alpha-64);
  }
</style>
