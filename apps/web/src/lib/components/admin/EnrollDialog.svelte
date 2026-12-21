<script lang="ts">
  import { enhance } from "$app/forms";

  import CopyCommand from "#lib/components/CopyCommand.svelte";
  import Button from "#lib/components/ui/Button.svelte";
  import Field from "#lib/components/ui/Field.svelte";
  import { formatWhen } from "#lib/format.js";
  import { setupCommand } from "#lib/machine-setup.js";

  let {
    origin,
    now,
    institution = "",
    error,
  }: { origin: string; now: Date; institution?: string; error?: string } = $props();

  let dialog = $state<HTMLDialogElement>();
  // The code is shown once, in the dialog that created it, and is gone when the dialog closes.
  let issued = $state<{ institution: string; code: string; expires_at: string } | null>(null);

  export function open() {
    dialog?.showModal();
  }
</script>

<dialog
  bind:this={dialog}
  class="dialog"
  aria-labelledby="enroll-title"
  onclose={() => (issued = null)}
>
  <h2 id="enroll-title" class="t-label-lg">Conectar un equipo</h2>
  {#if issued}
    <p class="t-body-sm muted">
      Quien administra el equipo en {issued.institution} lo ejecuta en una computadora con Docker, y esta se
      actualiza sola. El código va dentro, sirve una vez, solo se muestra ahora y vence {formatWhen(
        new Date(issued.expires_at),
        now,
      )}.
    </p>
    <CopyCommand command={setupCommand(issued.code, origin)} />
    <div class="dialog-actions">
      <Button type="button" variant="tertiary" onclick={() => dialog?.close()}>Listo</Button>
    </div>
  {:else}
    <form
      method="POST"
      action="?/enroll"
      use:enhance={() =>
        async ({ result, update }) => {
          await update({ reset: false });
          if (result.type === "success" && result.data?.enrollment) {
            issued = result.data.enrollment as typeof issued;
          }
        }}
      class="enroll"
    >
      <Field
        label="Institución"
        hint="La institución o persona que aporta el equipo. Se crea un comando de instalación que sirve una vez y vence en 7 días. El equipo queda aprobado."
        {error}
      >
        {#snippet children(props)}
          <!-- svelte-ignore a11y_autofocus -->
          <input
            {...props}
            name="institution"
            maxlength="80"
            autocomplete="organization"
            value={institution}
            class="control"
            autofocus
          />
        {/snippet}
      </Field>
      <div class="dialog-actions">
        <Button type="button" variant="tertiary" onclick={() => dialog?.close()}>Cancelar</Button>
        <Button type="submit">Crear comando</Button>
      </div>
    </form>
  {/if}
</dialog>

<style>
  .muted {
    color: var(--ink-alpha-64);
  }

  .dialog {
    width: min(600px, calc(100vw - 32px));
    padding: 24px;
    margin: auto;
    border: 1px solid var(--border-faint);
    border-radius: 16px;
    background: var(--surface);
    box-shadow: var(--menu-shadow);
    color: var(--ink);
  }

  .dialog::backdrop {
    background: rgb(0 0 0 / 32%);
  }

  .dialog[open] {
    display: flex;
    flex-direction: column;
    gap: 12px;
  }

  .enroll {
    display: flex;
    flex-direction: column;
    gap: 16px;
    margin-top: 4px;
  }

  .dialog-actions {
    display: flex;
    justify-content: flex-end;
    gap: 8px;
  }
</style>
