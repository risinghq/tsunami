<script lang="ts">
  import { page } from "$app/state";

  import { PASSWORD_MIN, problemList } from "#lib/auth-form.js";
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
  <title>{problems.length ? "Error: " : ""}Crear cuenta · Tsunami</title>
</svelte:head>

<AuthShell title="Crear cuenta" lead="Simulación de tsunamis a partir de un sismo.">
  <SocialSignIn providers={data.providers} />

  <AuthForm {problems} submit="Crear cuenta" pending="Creando…">
    {#if form?.existing}
      <Alert>
        Si es su cuenta,
        <a href="/login{page.url.search}" class="link">inicie sesión</a>.
      </Alert>
    {/if}

    <Field label="Nombre" id="name" error={form?.problems?.name}>
      {#snippet children(props)}
        <input
          {...props}
          name="name"
          type="text"
          autocomplete="name"
          spellcheck="false"
          value={form?.name ?? ""}
          class="control"
        />
      {/snippet}
    </Field>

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

    <Field
      label="Elija una contraseña"
      hint="Al menos {PASSWORD_MIN} caracteres."
      id="password"
      error={form?.problems?.password}
    >
      {#snippet children(props)}
        <PasswordInput {...props} name="password" autocomplete="new-password" />
      {/snippet}
    </Field>
  </AuthForm>

  {#snippet footer()}
    ¿Ya tiene cuenta?
    <a href="/login{page.url.search}">Iniciar sesión</a>
  {/snippet}
</AuthShell>

<style>
  .link {
    color: var(--tide-ink);
    font-weight: 450;
    text-decoration: underline;
  }
</style>
