<script lang="ts">
  import { enhance } from "$app/forms";
  import { page } from "$app/state";

  import Button from "#lib/components/ui/Button.svelte";
  import ChoiceCards from "#lib/components/ui/ChoiceCards.svelte";
  import type { Visibility } from "#lib/schema/visibility.js";

  /** Lets the owner of a finished run choose who may open it. A choice saves at once. */
  let { visibility, error }: { visibility: Visibility; error?: string | undefined } = $props();

  const CHOICES = [
    { value: "private", title: "Privada", text: "Solo usted la ve." },
    {
      value: "unlisted",
      title: "Con enlace",
      text: "La ve quien tenga el enlace, sin iniciar sesión. No aparece en la galería.",
    },
    {
      value: "public",
      title: "Pública",
      text: "Aparece en la galería y en los buscadores. Cualquiera puede verla.",
    },
  ] as const;

  // Seeded from the saved value; the page data catches up after each save.
  // svelte-ignore state_referenced_locally
  let choice = $state<Visibility>(visibility);
  let saving = $state(false);
  let copied = $state(false);

  const link = $derived(`${page.url.origin}${page.url.pathname}`);

  async function copy() {
    await navigator.clipboard.writeText(link);
    copied = true;
    setTimeout(() => (copied = false), 2000);
  }
</script>

<form
  method="POST"
  action="?/share"
  class="sharing"
  onchange={(event) => event.currentTarget.requestSubmit()}
  use:enhance={() => {
    saving = true;
    return async ({ update }) => {
      await update({ reset: false });
      saving = false;
    };
  }}
>
  <fieldset disabled={saving}>
    <legend class="t-label-lg">Quién puede verla</legend>
    <ChoiceCards name="visibility" choices={CHOICES} bind:value={choice} error={error ? [error] : undefined} />
  </fieldset>
  {#if visibility !== "private"}
    <div class="link">
      <p class="t-body-sm muted">
        La página muestra el sismo y los resultados. No muestra su nombre ni su correo.
      </p>
      <div>
        <Button type="button" variant="secondary" onclick={copy}>
          <span aria-live="polite">{copied ? "Enlace copiado" : "Copiar enlace"}</span>
        </Button>
      </div>
    </div>
  {/if}
  <noscript><Button type="submit" variant="secondary">Guardar</Button></noscript>
</form>

<style>
  .sharing,
  .link {
    display: flex;
    flex-direction: column;
    gap: 12px;
  }

  fieldset {
    display: flex;
    flex-direction: column;
    gap: 12px;
    padding: 0;
    border: 0;
    margin: 0;
  }

  /* The fieldset's gap does not reach its legend. */
  legend {
    margin-bottom: 12px;
  }

  .muted {
    color: var(--ink-alpha-64);
  }
</style>
