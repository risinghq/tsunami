import { prefersReducedMotion } from "svelte/motion";

import { formatDuration } from "#lib/arrivals.js";
import { errorMessage } from "#lib/error-message.js";
import type { Corner, Grid, GridImage } from "#lib/forecast-grid.js";
import type { ForecastGrids } from "#lib/forecast.js";
import {
  ARRIVAL_RAMP,
  DEPTH_RAMP,
  gridCorners,
  gridMax,
  gridQuantile,
  HEIGHT_RAMP,
  mercatorRows,
  paintGrid,
  valueAt,
} from "#lib/forecast-grid.js";
import { formatHeight } from "#lib/format.js";
import {
  type Frames,
  type FramesHeader,
  frameTop,
  frameValueAt,
  paintFrame,
  topMetres,
} from "#lib/surface-frames.js";

export type ForecastLayer = "height" | "arrival" | "surface" | "flood";

export interface ForecastSource {
  /** Null while the grids download. */
  grids: ForecastGrids | null;
  /** The run's sea-surface snapshots, fetched only when the reader opens them. Null when the run kept none. */
  frames: { header: FramesHeader; load: () => Promise<Frames> } | null;
  /** Whether the run brought water ashore. The flood is what its reader asked for, so it opens first. */
  flooded?: boolean;
}

// About eight frames a second: a two-hour run of 5-minute frames plays in three seconds, a long
// one of 120 frames in fifteen. The last frame holds a beat before the loop starts again.
const FRAME_MS = 125;

/** The top of a depth or height scale, at least the centimetre a calm sea needs. */
const scaleTop = (grid: Grid): number => Math.max(gridQuantile(grid, 0.995), 0.01);

/**
 * What a forecast map shows: the chosen layer painted as an image, its stations, and the
 * reading under the pointer. The map and the key that steers it read one instance, so a
 * page can place them apart. Construct it during a component's initialisation.
 */
export class ForecastView {
  surface = $state<Frames | null>(null);
  surfaceError = $state<string | null>(null);
  frame = $state(0);
  playing = $state(false);
  arrivalTop = $state(0);
  pointer = $state<Corner | null>(null);

  readonly #source: () => ForecastSource;
  #requested = false;
  #chosen = $state<ForecastLayer | null>(null);

  constructor(source: () => ForecastSource) {
    this.#source = source;

    // The frames are megabytes, so they load the first time the reader opens them, and play at
    // once unless the reader asked for less motion.
    $effect(() => {
      const frames = this.frames;
      if (this.layer !== "surface" || this.#requested || !frames) return;
      this.#requested = true;
      void this.#loadSurface(frames.load);
    });

    $effect(() => {
      const surface = this.surface;
      if (!this.playing || this.layer !== "surface" || !surface) return;
      const count = surface.header.count;
      let wait = 0;
      const timer = setInterval(() => {
        if (this.frame < count - 1) this.frame++;
        else if (++wait > 6) {
          wait = 0;
          this.frame = 0;
        }
      }, FRAME_MS);
      return () => {
        clearInterval(timer);
      };
    });

    // The arrival slider is a clock: cells the wave reaches later stay clear.
    $effect.pre(() => {
      if (this.grids) this.arrivalTop = this.arrivalMax;
    });
  }

  async #loadSurface(load: () => Promise<Frames>) {
    try {
      this.surface = await load();
      this.playing = !prefersReducedMotion.current;
    } catch (failure) {
      this.surfaceError = errorMessage(failure);
    }
  }

  get layer(): ForecastLayer {
    return this.#chosen ?? (this.flooded ? "flood" : "height");
  }

  set layer(layer: ForecastLayer) {
    this.#chosen = layer;
  }

  get flooded() {
    return this.#source().flooded ?? false;
  }

  get grids() {
    return this.#source().grids;
  }

  get frames() {
    return this.#source().frames;
  }

  readonly heightMax = $derived(this.grids ? gridMax(this.grids.height) : 0);
  readonly arrivalMax = $derived(this.grids ? gridMax(this.grids.arrival) : 0);
  readonly floodMax = $derived(this.grids?.flood ? gridMax(this.grids.flood) : 0);

  // A few cells near the source dwarf the coast, so these scales top at the 99.5th percentile.
  readonly heightTop = $derived(this.grids ? scaleTop(this.grids.height) : 0);
  readonly floodTop = $derived(this.grids?.flood ? scaleTop(this.grids.flood) : 0);

  readonly #surfaceRows = $derived(this.surface ? mercatorRows(this.surface.header) : null);
  readonly surfaceTime = $derived(this.surface ? this.surface.header.time[this.frame] : 0);
  readonly #frameTopByte = $derived(this.surface ? frameTop(this.surface, this.frame) : 2);
  readonly frameMetres = $derived(
    this.surface ? topMetres(this.surface.header, this.#frameTopByte) : 0,
  );

  readonly grid = $derived(this.grids && this.layer !== "surface" ? this.grids[this.layer] : null);
  readonly top = $derived(
    this.layer === "flood"
      ? this.floodTop
      : this.layer === "height"
        ? this.heightTop
        : this.arrivalTop,
  );
  /** The largest value of the layer, which its scale may stop short of. */
  readonly max = $derived(
    this.layer === "flood"
      ? this.floodMax
      : this.layer === "height"
        ? this.heightMax
        : this.arrivalMax,
  );
  readonly ramp = $derived(
    this.layer === "flood" ? DEPTH_RAMP : this.layer === "height" ? HEIGHT_RAMP : ARRIVAL_RAMP,
  );

  readonly image = $derived.by((): GridImage | null => {
    if (this.layer === "surface") {
      const surface = this.surface;
      if (!surface || !this.#surfaceRows) return null;
      const { width, height } = surface.header;
      const pixels = paintFrame(
        surface,
        this.frame,
        this.#surfaceRows,
        new Uint8ClampedArray(width * height * 4),
        this.#frameTopByte,
      );
      return { image: new ImageData(pixels, width, height), corners: gridCorners(surface.header) };
    }
    const grid = this.grid;
    if (!grid) return null;
    // Seas the wave barely touches fade to clear, so 0 m does not paint the whole basin the
    // colour of a small wave.
    const fadeTo = Math.min(0.02, this.top / 4);
    const pixels = paintGrid(grid, {
      ramp: this.ramp,
      top: this.top,
      fade: this.layer === "height" ? [fadeTo / 4, fadeTo] : undefined,
      clearAbove: this.layer === "arrival",
    });
    return {
      image: new ImageData(pixels, grid.header.width, grid.header.height),
      corners: gridCorners(grid.header),
    };
  });

  readonly readout = $derived.by(() => {
    const pointer = this.pointer;
    if (pointer && this.layer === "surface" && this.surface) {
      const value = frameValueAt(this.surface, this.frame, pointer.lon, pointer.lat);
      return value === null
        ? "Sin dato"
        : `${value >= 0 ? "+" : "−"}${formatHeight(Math.abs(value))}`;
    }
    if (!pointer || !this.grid) return null;
    const value = valueAt(this.grid, pointer.lon, pointer.lat);
    if (value === null) return this.layer === "flood" ? "Sin inundación" : "Sin dato";
    return this.show(value);
  });

  show(value: number): string {
    return this.layer === "arrival" ? formatDuration(value / 60) : formatHeight(value);
  }
}
