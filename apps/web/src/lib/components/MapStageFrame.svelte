<script lang="ts">
  import { page } from "$app/state";
  import { untrack } from "svelte";
  import { MediaQuery } from "svelte/reactivity";

  import type { Snippet } from "svelte";

  import Map from "./Map.svelte";
  import { MapStage, setMapStage, type StageView } from "#lib/map-stage.svelte.js";
  import { DEFAULT_EPICENTRE } from "#lib/schema/earthquake.js";

  let { children }: { children: Snippet } = $props();

  // One map and one set of panels serve every page of the layout that holds this frame, so moving
  // between pages swaps their contents and never rebuilds the map or moves a panel.
  const stage = new MapStage();
  setMapStage(stage);

  const FALLBACK: StageView = { ...DEFAULT_EPICENTRE, faultCorners: null, interactive: false, zoom: 4 };
  const view = $derived(stage.content?.view ?? FALLBACK);
  const right = $derived(stage.content?.right ?? null);

  // The panels float over the map only on a wide screen; there the map keeps its data clear of them.
  const wide = new MediaQuery("min-width: 996px");
  const RIGHT_WIDTH = 360;
  const padding = $derived(
    wide.current
      ? { top: 16, right: right ? RIGHT_WIDTH + 32 : 16, bottom: 16, left: 452 }
      : { top: 0, right: 0, bottom: 0, left: 0 },
  );

  // A new page, or a new run on the same page, looks at its own epicentre.
  let map = $state<Map>();
  $effect(() => {
    void page.url.pathname;
    untrack(() => map?.recentre(0));
  });
</script>

{@render children()}

<div class="stage" style:--right-width="{RIGHT_WIDTH}px">
  <Map
    bind:this={map}
    lat={view.lat}
    lon={view.lon}
    faultCorners={view.faultCorners}
    grid={view.grid ?? null}
    extent={view.extent ?? null}
    points={view.points ?? []}
    interactive={view.interactive}
    zoom={view.zoom}
    onplace={view.onplace}
    onpointer={view.onpointer}
    {padding}
    bleed
    cooperative={!wide.current}
    class="map"
  />

  <div class="panel left">
    {#if stage.content}{@render stage.content.left()}{/if}
  </div>

  {#if right}
    <div class="panel right" class:first={stage.content?.rightFirst}>{@render right()}</div>
  {/if}
</div>

<style>
  .stage {
    display: flex;
    flex-direction: column;
  }

  .stage :global(.map) {
    height: 42dvh;
    flex: none;
  }

  .panel {
    padding: 24px 16px;
    border-bottom: 1px solid var(--border-faint);
    background: var(--surface);
  }

  /* On a phone the panels stack under the map; a page may put its right panel first. */
  .right.first {
    order: -1;
  }

  .stage :global(.map) {
    order: -2;
  }

  @media (min-width: 640px) {
    .panel {
      padding-inline: 32px;
    }
  }

  /* The map fills the stage and the panels float over it. */
  @media (min-width: 996px) {
    .stage {
      position: relative;
      height: 100%;
    }

    .stage :global(.map) {
      position: absolute;
      inset: 0;
      height: auto;
    }

    .panel {
      position: absolute;
      z-index: 2;
      overflow-y: auto;
      overscroll-behavior: contain;
      padding: 24px;
      border: 0;
      border-radius: 12px;
      box-shadow: var(--float-shadow);
    }

    .left {
      top: 16px;
      bottom: 16px;
      left: 16px;
      width: 420px;
    }

    /* The card hangs from the top, level with the left panel, so its controls stay in place when its
       contents change. The zoom buttons and the map credits keep the corner below it. */
    .right {
      top: 16px;
      right: 16px;
      width: var(--right-width);
      max-height: calc(100% - 184px);
      padding: 20px;
    }

    .stage :global(.zoom) {
      top: auto;
      right: 16px;
      bottom: 52px;
    }

    .stage :global(.maplibregl-ctrl-attrib) {
      margin: 0 16px 16px 0;
    }
  }
</style>
