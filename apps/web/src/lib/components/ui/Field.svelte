<script lang="ts">
  import type { Snippet } from "svelte";

  let {
    label,
    hint,
    error,
    id: givenId,
    children,
  }: {
    label: string;
    hint?: string;
    error?: string | string[] | null;
    /** A fixed id, for an error summary that links to the input. */
    id?: string;
    /** Receives the attributes that tie the input to its label, hint and error. */
    children: Snippet<[{ id: string; "aria-describedby": string | undefined; "aria-invalid": boolean }]>;
  } = $props();

  const generatedId = $props.id();
  const id = $derived(givenId ?? generatedId);
  const message = $derived(Array.isArray(error) ? error[0] : error);
  const describedBy = $derived(
    [hint ? `${id}-hint` : "", message ? `${id}-error` : ""].filter(Boolean).join(" ") || undefined,
  );
</script>

<!-- The hint sits under the label and the error right above the input, where an on-screen
     keyboard or an autofill list cannot cover it. -->
<div class="field">
  <label for={id} class="t-label-md">{label}</label>
  {#if hint}
    <p id="{id}-hint" class="t-body-sm hint">{hint}</p>
  {/if}
  {#if message}
    <p id="{id}-error" class="t-body-sm error">
      <svg viewBox="0 0 16 16" aria-hidden="true"><circle cx="8" cy="8" r="7" /><path d="M8 4.5v4M8 11v.5" /></svg>
      {message}
    </p>
  {/if}
  {@render children({ id, "aria-describedby": describedBy, "aria-invalid": !!message })}
</div>

<style>
  .field {
    display: flex;
    flex-direction: column;
    gap: 6px;
  }

  label {
    display: block;
    color: var(--ink);
  }

  .hint {
    margin-top: -2px;
    color: var(--ink-alpha-64);
  }

  .error {
    display: flex;
    align-items: flex-start;
    gap: 6px;
    color: var(--danger);
    font-weight: 450;
  }

  .error svg {
    width: 16px;
    height: 16px;
    flex-shrink: 0;
    margin-top: 2px;
    fill: none;
    stroke: currentColor;
    stroke-linecap: round;
    stroke-width: 1.5;
  }
</style>
