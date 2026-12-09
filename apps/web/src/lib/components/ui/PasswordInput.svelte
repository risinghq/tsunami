<script lang="ts">
  let {
    name,
    autocomplete,
    ...field
  }: {
    name: string;
    autocomplete: "current-password" | "new-password";
    id: string;
    "aria-describedby": string | undefined;
    "aria-invalid": boolean;
  } = $props();

  let shown = $state(false);
</script>

<!-- A visible password replaces a confirm field: the user checks what they typed instead of
     typing it twice. -->
<div class="password">
  <input
    {...field}
    {name}
    {autocomplete}
    type={shown ? "text" : "password"}
    autocapitalize="none"
    autocorrect="off"
    spellcheck="false"
    class="control"
  />
  <button
    type="button"
    class="toggle t-label-md"
    aria-controls={field.id}
    aria-pressed={shown}
    onclick={() => (shown = !shown)}
  >
    {shown ? "Ocultar" : "Mostrar"}<span class="sr-only"> contraseña</span>
  </button>
</div>

<style>
  .password {
    position: relative;
  }

  input {
    padding-right: 84px;
  }

  .toggle {
    position: absolute;
    top: 4px;
    right: 4px;
    bottom: 4px;
    min-width: 72px;
    padding-inline: 10px;
    border-radius: 7px;
    color: var(--tide-ink);
    transition: background-color 0.15s var(--ease-panel);
  }

  .toggle:hover {
    background: var(--ink-alpha-4);
  }

  .toggle:focus-visible {
    outline: 2px solid var(--tide-ink);
    outline-offset: -2px;
  }
</style>
