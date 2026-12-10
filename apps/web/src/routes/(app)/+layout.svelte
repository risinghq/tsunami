<script lang="ts">
  import { page } from "$app/state";

  import AppHeader from "#lib/components/AppHeader.svelte";

  let { data, children } = $props();

  // A simulation's form and its result are full-screen maps; every other app page reads as a column.
  const fullBleed = $derived(page.route.id === "/(app)/new" || page.route.id === "/(app)/simulations/[id]");
</script>

<a href="#contenido" class="skip t-label-md">Saltar al contenido</a>
<AppHeader user={data.user} />
<main id="contenido" class:column={!fullBleed} class:full={fullBleed}>
  {@render children()}
</main>

<style>
  .skip {
    position: fixed;
    top: 8px;
    left: 8px;
    z-index: 130;
    padding: 8px 12px;
    border: 1px solid var(--control-border);
    border-radius: 10px;
    background: var(--surface);
    color: var(--ink);
    transform: translateY(-64px);
  }

  .skip:focus {
    transform: none;
  }

  main {
    position: relative;
    min-height: calc(100dvh - var(--app-header-height));
    padding-bottom: 80px;
  }

  main.full {
    padding: 0;
  }

  /* A phone stacks the panels under the map and scrolls; a wide screen fits the stage to the window. */
  @media (min-width: 996px) {
    main.full {
      height: calc(100dvh - var(--app-header-height));
      min-height: 0;
    }
  }
</style>
