import { untrack } from "svelte";

import { portArrivals } from "#lib/arrivals.js";
import { type Estimate, isStale, requestEstimate, shownResult } from "#lib/estimate.js";
import type { EarthquakeForm } from "#lib/schema/earthquake.js";

/**
 * The estimate of a quake that changes while someone edits it, or none while `quake` is null.
 * Construct it during a component's initialisation.
 */
export class EstimateView {
  #estimate = $state.raw<Estimate>({ state: "incomplete" });
  #attempt = $state(0);

  constructor(quake: () => EarthquakeForm | null) {
    // Edits that leave the same values must not ask again, and a string compares by value.
    const key = $derived(JSON.stringify(quake()));
    // The closure matters: in a constructor's own scope Svelte reads a private field untracked.
    const request = $derived.by(() => ({ key, attempt: this.#attempt, values: untrack(quake) }));

    // Loading from the first paint, so the panel shows its skeleton and does not grow later.
    if (untrack(quake)) this.#estimate = { state: "loading", last: null };

    $effect(() => {
      const { values } = request;
      if (!values) {
        this.#estimate = { state: "incomplete" };
        return undefined;
      }
      const last = untrack(() => this.shown);
      return requestEstimate(values, last, (next) => {
        this.#estimate = next;
      });
    });
  }

  readonly state = $derived.by(() => this.#estimate.state);
  /**
   * The newest result, or the previous one while an edit is pending. Read it with the event it
   * was computed for, never the form's.
   */
  readonly shown = $derived.by(() => shownResult(this.#estimate));
  readonly stale = $derived.by(() => isStale(this.#estimate));
  readonly firstArrival = $derived.by(() =>
    this.shown
      ? portArrivals(this.shown.preview.travel_times, this.shown.input.origin).at(0)
      : undefined,
  );
  /** The fault's outline, only while the epicentre it was computed for still stands. */
  readonly faultCorners = $derived.by(() =>
    this.#estimate.state === "ready"
      ? this.#estimate.result.preview.calculation.rectangle_corners.map(({ lat, lon }) => ({
          lat,
          lon,
        }))
      : null,
  );

  retry(): void {
    this.#attempt += 1;
  }
}
