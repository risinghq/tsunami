<script lang="ts">
  import type { Snippet } from "svelte";

  import AppHeader, { type Viewer } from "./AppHeader.svelte";

  let {
    user,
    full = false,
    fit = false,
    children,
  }: {
    user: Viewer | null;
    /** The page is a full-screen map stage. */
    full?: boolean;
    /** On a wide screen the page fits the window and its own lists scroll. */
    fit?: boolean;
    children: Snippet;
  } = $props();
</script>

<a href="#contenido" class="skip t-label-md">Saltar al contenido</a>
<AppHeader {user} />
<main id="contenido" class:column={!full} class:full class:fit>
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
