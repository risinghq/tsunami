<script lang="ts">
  import { page } from "$app/state";

  import { problemList } from "#lib/auth-form.js";
  import AuthForm from "#lib/components/AuthForm.svelte";
  import AuthShell from "#lib/components/AuthShell.svelte";
  import Alert from "#lib/components/ui/Alert.svelte";
  import Field from "#lib/components/ui/Field.svelte";
  import PasswordInput from "#lib/components/ui/PasswordInput.svelte";
  import SocialSignIn from "#lib/components/SocialSignIn.svelte";

  let { data, form } = $props();

  const problems = $derived(problemList(form?.problems));
</script>

<svelte:head>
  <title>{problems.length ? "Error: " : ""}Iniciar sesión · Tsunami</title>
</svelte:head>

<AuthShell title="Iniciar sesión en Tsunami" lead="Simulación de tsunamis a partir de un sismo.">
  {#if data.passwordChanged && !form}
    <div class="notice"><Alert>Su contraseña cambió. Inicie sesión con la nueva.</Alert></div>
  {/if}
  {#if data.providerError}
    <div class="notice"><Alert tone="error">{data.providerError}</Alert></div>
  {/if}

  <SocialSignIn providers={data.providers} />

  <AuthForm {problems} submit="Iniciar sesión" pending="Ingresando…">
    <Field label="Correo" id="email" error={form?.problems?.email}>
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

    <Field label="Contraseña" id="password" error={form?.problems?.password}>
      {#snippet children(props)}
        <PasswordInput {...props} name="password" autocomplete="current-password" />
      {/snippet}
    </Field>

    <a href="/forgot-password" class="t-body-sm forgot">¿Olvidó su contraseña?</a>
  </AuthForm>

  {#snippet footer()}
    ¿No tiene cuenta?
    <a href="/signup{page.url.search}">Crear cuenta</a>
  {/snippet}
</AuthShell>

<style>
  .notice {
    margin-bottom: 20px;
  }

  .forgot {
    display: inline-flex;
    min-height: 44px;
    align-items: center;
    align-self: flex-start;
    margin-block: -12px;
    color: var(--tide-ink);
    font-weight: 450;
  }

  .forgot:hover {
    text-decoration: underline;
  }
</style>
