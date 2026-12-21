import { errorMessage } from "#lib/error-message.js";
import {
  floodExtent,
  type ForecastDocuments,
  type ForecastGrids,
  framesHeader,
  gridExtent,
  isForecast,
  loadFrames,
  loadGrids,
  readDocuments,
} from "#lib/forecast.js";
import { ForecastView } from "#lib/forecast-view.svelte.js";
import { followJob, type JobFrame } from "#lib/job-progress.js";
import type { Calculation, TravelTimes } from "#lib/schema/compute.js";
import { isFinished, type JobProgress, milestonesOf } from "#lib/simulation-status.js";

/** The part of a run that changes while it computes. */
interface LiveRun {
  status: string;
  /** What a person reads about the run; once it failed, why. */
  details: string | null;
  jobs: JobProgress[];
  calculation: Calculation | null;
  travelTimes: TravelTimes | null;
  error: string | null;
  outputs: string[];
}

/** A run as the page loaded it. */
export interface RunSource extends LiveRun {
  id: string;
  documents: ForecastDocuments;
  /** Set once the run's files were deleted. */
  outputsExpiredAt: Date | null;
}

function liveRun(source: RunSource): LiveRun {
  const { status, details, jobs, calculation, travelTimes, error, outputs } = source;
  return { status, details, jobs, calculation, travelTimes, error, outputs };
}

// A frame leaves out what it has no news of, so the source and the arrivals stay once known.
function nextRun(run: LiveRun, frame: JobFrame): LiveRun {
  return {
    status: frame.status,
    details: frame.details,
    jobs: frame.jobs,
    calculation: frame.calculation ?? run.calculation,
    travelTimes: frame.travel_times ?? run.travelTimes,
    error: frame.error,
    outputs: frame.outputs,
  };
}

/**
 * A run's page: its progress, followed until it finishes, then its results and the grids that
 * colour the map. Construct it during a component's initialisation. `onfinished` loads the
 * finished run into the source.
 */
export class RunView {
  live: LiveRun;
  reconnecting = $state(false);
  lostStream = $state(false);
  /** What stopped the grids from loading. */
  gridError = $state<string | null>(null);

  #grids = $state.raw<ForecastGrids | null>(null);
  readonly #source: () => RunSource;
  readonly forecast: ForecastView;

  constructor(source: () => RunSource, onfinished: () => void) {
    this.#source = source;
    this.live = $state.raw(liveRun(source()));
    // Its effect reads this at once, so the source has to be set by now.
    this.forecast = new ForecastView(() => ({
      grids: this.#grids,
      frames: this.#frames,
      flooded: this.#floodExtent !== null,
    }));
    $effect(() => this.#follow(onfinished));
    $effect(() => this.#load());
  }

  readonly finished = $derived.by(() => isFinished(this.live.status));
  readonly completed = $derived.by(() => this.live.status === "completed");
  readonly milestones = $derived.by(() =>
    milestonesOf({
      status: this.live.status,
      jobs: this.live.jobs,
      hasSource: this.live.calculation !== null,
      hasArrivals: this.live.travelTimes !== null,
    }),
  );

  // The run's row carries the records, so they render with the page. Only the grids, megabytes
  // that colour the map, are fetched; their files expire with retention while the records stay.
  readonly #read = $derived.by(() => readDocuments(this.#source().documents));
  readonly records = $derived.by(() => this.#read.records);
  readonly flood = $derived.by(() => this.#read.flood);
  readonly error = $derived.by(() => this.#read.error ?? this.gridError);

  // Primitives, so a new `live` object with the same outputs does not fetch again.
  readonly #gridBase = $derived.by(() => {
    const { id, outputsExpiredAt } = this.#source();
    return this.completed && !outputsExpiredAt && isForecast(this.live.outputs)
      ? `/simulations/${id}/outputs`
      : null;
  });
  /** Whether the run has grids to paint, known before they load. */
  readonly hasGrids = $derived.by(() => this.#gridBase !== null);

  // A run from before the timelapse kept no frames, and the layer stays hidden.
  readonly #frames = $derived.by(() => {
    const header = framesHeader(this.#source().documents);
    const base = this.#gridBase;
    if (!header || base === null || !this.live.outputs.includes("surface_frames")) return null;
    return { header, load: () => loadFrames(fetch, base, header) };
  });

  readonly #oceanExtent = $derived.by(() => gridExtent(this.#source().documents));
  readonly #floodExtent = $derived.by(() => floodExtent(this.#source().documents, this.flood));

  /** What the map frames. The flood covers one bay, which is a dot on the ocean's map. */
  readonly extent = $derived.by(() =>
    this.hasGrids && this.forecast.layer === "flood" ? this.#floodExtent : this.#oceanExtent,
  );

  #follow(onfinished: () => void): (() => void) | undefined {
    const source = this.#source();
    this.live = liveRun(source);
    if (isFinished(source.status)) return undefined;

    const stop = followJob(`/simulations/${source.id}/status`, {
      onFrame: (frame) => {
        this.live = nextRun(this.live, frame);
      },
      onReconnecting: (reconnecting) => {
        this.reconnecting = reconnecting;
      },
      onGaveUp: () => {
        this.lostStream = true;
      },
      onFinished: onfinished,
    });
    return () => {
      stop();
      this.reconnecting = false;
      this.lostStream = false;
    };
  }

  #load(): (() => void) | undefined {
    this.#grids = null;
    this.gridError = null;
    const base = this.#gridBase;
    if (base === null) return undefined;
    const left = new AbortController();
    void this.#loadGrids(base, this.#source().documents, left.signal);
    return () => {
      left.abort();
    };
  }

  async #loadGrids(base: string, documents: ForecastDocuments, left: AbortSignal): Promise<void> {
    try {
      const grids = await loadGrids(fetch, base, documents);
      if (!left.aborted) this.#grids = grids;
    } catch (error) {
      if (!left.aborted) this.gridError = errorMessage(error);
    }
  }
}
