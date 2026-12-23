<script lang="ts">
  import { page } from "$app/state";

  const missing = $derived(page.status === 404);
</script>

<h1 class="t-h3">{missing ? "Esta página no está en la guía" : "No se pudo abrir la página"}</h1>
<p class="lead">
  {#if missing}
    Revise el enlace, busque el tema arriba o empiece por <a href="/docs">Qué es Tsunami</a>.
  {:else}
    Intente de nuevo en un momento.
  {/if}
</p>

<style>
  h1 {
    margin-bottom: 12px;
  }
</style>
