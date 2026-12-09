<script lang="ts">
  import { problemList } from "#lib/auth-form.js";
  import AuthForm from "#lib/components/AuthForm.svelte";
  import AuthShell from "#lib/components/AuthShell.svelte";
  import Field from "#lib/components/ui/Field.svelte";

  let { form } = $props();

  const problems = $derived(problemList(form?.problems));
  const sent = $derived(form?.sent ?? null);
</script>

<svelte:head>
  <title>{problems.length ? "Error: " : ""}Restablecer contraseña · Tsunami</title>
</svelte:head>

<AuthShell title={sent ? "Revise su correo" : "Restablecer contraseña"}>
  {#if sent}
    <div class="sent t-body-md" role="status">
      <p>Si existe una cuenta con <strong>{sent}</strong>, le enviamos un enlace para elegir una contraseña nueva.</p>
      <p>El enlace vence en una hora. Si no llega en unos minutos, revise la carpeta de spam.</p>
    </div>
  {:else}
    <p class="t-body-md intro">Le enviaremos un enlace para elegir una contraseña nueva.</p>
    <AuthForm {problems} submit="Enviar enlace" pending="Enviando…">
      <Field label="Correo" id="email" error={form?.problems.email}>
        {#snippet children(props)}
          <input
            {...props}
            name="email"
            type="email"
            autocomplete="email"
            autocapitalize="none"
            autocorrect="off"
            spellcheck="false"
            value={form?.email ?? ""}
            class="control"
          />
        {/snippet}
      </Field>
    </AuthForm>
  {/if}

  {#snippet footer()}
    <a href="/login">Volver a iniciar sesión</a>
  {/snippet}
</AuthShell>

<style>
  .intro {
    margin-bottom: 20px;
    color: var(--ink-alpha-64);
  }

  .sent {
    display: flex;
    flex-direction: column;
    gap: 12px;
    color: var(--ink);
  }

  strong {
    font-weight: 500;
  }
</style>
