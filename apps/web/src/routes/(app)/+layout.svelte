<script lang="ts">
  import { page } from "$app/state";

  import AppHeader from "#lib/components/AppHeader.svelte";

  let { data, children } = $props();

  // A simulation's form and its result are full-screen maps; every other app page reads as a column.
  const fullBleed = $derived(page.route.id?.startsWith("/(app)/(map)/") ?? false);
  // Administración is read at a glance, so on a wide screen it fits the window and its lists scroll.
  const fit = $derived(page.route.id === "/(app)/admin");
</script>

<a href="#contenido" class="skip t-label-md">Saltar al contenido</a>
<AppHeader user={data.user} />
<main id="contenido" class:column={!fullBleed} class:full={fullBleed} class:fit>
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
    main.fit {
      display: flex;
      height: calc(100dvh - var(--app-header-height));
      min-height: 0;
      flex-direction: column;
      padding-bottom: 0;
    }

    main.full {
      height: calc(100dvh - var(--app-header-height));
      min-height: 0;
    }
  }
</style>
