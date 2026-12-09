<script lang="ts">
  import { PASSWORD_MIN, problemList } from "#lib/auth-form.js";
  import AuthForm from "#lib/components/AuthForm.svelte";
  import AuthShell from "#lib/components/AuthShell.svelte";
  import Button from "#lib/components/ui/Button.svelte";
  import Field from "#lib/components/ui/Field.svelte";
  import PasswordInput from "#lib/components/ui/PasswordInput.svelte";

  let { data, form } = $props();

  const problems = $derived(problemList(form?.problems));
  const expired = $derived(data.token === null || form?.expired === true);
</script>

<svelte:head>
  <title>{problems.length ? "Error: " : ""}Elegir contraseña · Tsunami</title>
</svelte:head>

<AuthShell title={expired ? "El enlace ya no sirve" : "Elija una contraseña nueva"}>
  {#if expired}
    <div class="expired">
      <p class="t-body-md">
        Los enlaces vencen en una hora y sirven una sola vez. Pida otro y use el más reciente.
      </p>
      <Button href="/forgot-password" class="w-full">Pedir otro enlace</Button>
    </div>
  {:else}
    <AuthForm {problems} submit="Guardar contraseña" pending="Guardando…">
      <Field
        label="Contraseña nueva"
        hint="Al menos {PASSWORD_MIN} caracteres. Se cerrarán sus otras sesiones."
        id="password"
        error={form?.problems?.password}
      >
        {#snippet children(props)}
          <PasswordInput {...props} name="password" autocomplete="new-password" />
        {/snippet}
      </Field>
    </AuthForm>
  {/if}

  {#snippet footer()}
    <a href="/login">Volver a iniciar sesión</a>
  {/snippet}
</AuthShell>

<style>
  .expired {
    display: flex;
    flex-direction: column;
    gap: 20px;
  }
</style>
