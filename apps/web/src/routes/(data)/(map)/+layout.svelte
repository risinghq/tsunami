<script lang="ts">
  import MapStageFrame from "#lib/components/MapStageFrame.svelte";

  let { children } = $props();
</script>

<MapStageFrame>{@render children()}</MapStageFrame>
