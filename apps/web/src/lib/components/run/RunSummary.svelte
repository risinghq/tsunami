<script lang="ts">
  import Figure from "#lib/components/ui/Figure.svelte";
  import { formatDuration, type PortArrival } from "#lib/arrivals.js";
  import { firstReached, formatPeak, highestPeak, type StationRecord } from "#lib/station-records.js";

  interface Props {
    /** A forecast's stations, or null when it has not read them. */
    stations: StationRecord[] | null;
    /** The travel times' ports by arrival, for a run that keeps no station records. */
    arrivals: PortArrival[];
    /** Whether the run is a forecast, whose stations give the figures. */
    forecast: boolean;
  }

  let { stations, arrivals, forecast }: Props = $props();

  const first = $derived(stations && firstReached(stations));
  const peak = $derived(stations && highestPeak(stations));
</script>

<section aria-label="Resumen" class="figures">
  {#if forecast}
    {#if first}
      <Figure label="Primera ola" value={formatDuration((first.arrival ?? 0) / 60)} detail={first.name} />
    {/if}
    {#if peak}
      <Figure label="Altura máxima" value={formatPeak(peak)} detail={peak.name} />
      {#if !first}
        <p class="t-body-md small">La ola no alcanza 1 cm en ninguna estación.</p>
      {/if}
    {/if}
  {:else if arrivals.length > 0}
    <Figure
      label="Primera ola"
      value={formatDuration(arrivals[0].minutes)}
      detail="{arrivals[0].port} · {arrivals[0].clock} UTC"
    />
  {/if}
</section>

<style>
  .figures {
    display: flex;
    flex-wrap: wrap;
    gap: 12px;
  }

  .small {
    flex-basis: 100%;
  }
</style>
