<script lang="ts">
  import { page } from "$app/state";

  import { portArrivals } from "#lib/arrivals.js";
  import QuakeCard from "#lib/components/QuakeCard.svelte";
  import SeaMap from "#lib/components/SeaMap.svelte";
  import { EstimateView } from "#lib/estimate-view.svelte.js";
  import { canSimulate, type EarthquakeForm } from "#lib/schema/earthquake.js";

  const PISCO: EarthquakeForm = {
    magnitude: 8,
    depth: 39,
    latitude: -13.386,
    longitude: -76.603,
    datetime: "2007-08-15T23:40",
    points: [],
  };

  let quake = $state.raw(PISCO);
  const estimate = new EstimateView(() => (canSimulate(quake) ? quake : null));
  const shown = $derived(estimate.shown);
  const arrivals = $derived(
    shown && !estimate.stale ? portArrivals(shown.preview.travel_times, shown.input.origin) : [],
  );

  const edit = (change: Partial<EarthquakeForm>) => (quake = { ...quake, ...change });

  /** Peru's coast. On a phone it moves left, so the southernmost port's name fits on the land. */
  const frame = (width: number) => ({ north: 1, south: -24, lon: -76, x: Math.min(width * 0.42, width - 230) });
</script>

<figure>
  <div class="sea">
    <SeaMap
      epicentre={{ lat: quake.latitude, lon: quake.longitude }}
      {arrivals}
      {frame}
      onpick={({ lat, lon }) => edit({ latitude: Number(lat.toFixed(2)), longitude: Number(lon.toFixed(2)) })}
    />
  </div>
  <div class="card">
    <QuakeCard {quake} {estimate} signedIn={page.data.user !== null} onedit={edit} />
    <button type="button" class="t-label-md" disabled={quake === PISCO} onclick={() => (quake = PISCO)}>
      Volver a Pisco 2007
    </button>
  </div>
</figure>

<style>
  figure {
    display: grid;
    margin: 24px 0;
    overflow: hidden;
    border: 1px solid var(--border-faint);
    border-radius: 12px;
  }

  .sea {
    position: relative;
    height: 360px;
  }

  .card {
    padding: 12px;
  }

  /* The card keeps its own spacing inside the guide's prose. */
  figure .card :global(p + p) {
    margin-top: 0;
  }

  button {
    width: 100%;
    min-height: 44px;
    color: var(--tide-ink);
  }

  button:disabled {
    color: var(--ink-alpha-48);
  }

  @media (min-width: 640px) {
    figure {
      grid-template-columns: 1fr 296px;
    }

    .sea {
      height: auto;
    }
  }
</style>
