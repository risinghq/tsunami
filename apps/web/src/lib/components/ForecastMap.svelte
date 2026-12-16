<script lang="ts">
  import ForecastKey from "./ForecastKey.svelte";
  import type { Corner, GridImage } from "#lib/forecast-grid.js";

  import Map from "./Map.svelte";
  import type { ForecastGrids, ForecastRecords } from "#lib/forecast.js";
  import { ForecastView } from "#lib/forecast-view.svelte.js";
  import type { Frames, FramesHeader } from "#lib/surface-frames.js";

  let {
    records,
    grids,
    frames = null,
    extent,
    error = null,
    lat,
    lon,
    faultCorners,
  }: {
    records: ForecastRecords | null;
    /** Null while the grids download; the map and stations show meanwhile. */
    grids: ForecastGrids | null;
    frames?: { header: FramesHeader; load: () => Promise<Frames> } | null;
    /** The grids' area, known from their headers before the files arrive. */
    extent: GridImage["corners"] | null;
    /** Why the grids could not be read. */
    error?: string | null;
    lat: number;
    lon: number;
    faultCorners: Corner[] | null;
  } = $props();

  const view = new ForecastView(() => ({ records, grids, frames }));
</script>

<Map
  {lat}
  {lon}
  {faultCorners}
  grid={view.image}
  {extent}
  points={view.points}
  onpointer={(p) => (view.pointer = p)}
  interactive={false}
  zoom={5}
  class="h-72 lg:h-[28rem]"
/>

<div class="key">
  <ForecastKey {view} {error} />
</div>

<style>
  .key {
    margin-top: 12px;
  }
</style>
