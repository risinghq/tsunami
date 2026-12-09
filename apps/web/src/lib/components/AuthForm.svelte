<script lang="ts">
  import { enhance } from "$app/forms";
  import type { Snippet } from "svelte";
  import { tick } from "svelte";

  import Button from "#lib/components/ui/Button.svelte";
  import ErrorSummary, { type Problem } from "#lib/components/ui/ErrorSummary.svelte";

  let {
    problems,
    submit,
    pending,
    children,
  }: { problems: Problem[]; submit: string; pending: string; children: Snippet } = $props();

  let summary = $state<ErrorSummary>();
  let sending = $state(false);
</script>

<!-- The server checks the form and lists every problem at once; the browser's own checks
     are off, so the user sees one summary in one language. The button stays enabled, and a
     second press while the first is in flight is dropped. -->
<form
  method="POST"
  novalidate
  class="form"
  use:enhance={({ cancel }) => {
    if (sending) return cancel();
    sending = true;
    return async ({ update }) => {
      await update({ reset: false });
      sending = false;
      await tick();
      if (problems.length) summary?.focus();
    };
  }}
>
  <ErrorSummary bind:this={summary} {problems} />
  {@render children()}
  <Button type="submit" class="w-full" aria-busy={sending}>
    {sending ? pending : submit}
  </Button>
</form>

<style>
  .form {
    display: flex;
    flex-direction: column;
    gap: 16px;
  }
</style>
