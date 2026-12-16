import { prefersReducedMotion } from "svelte/motion";

import { formatDuration } from "#lib/arrivals.js";
import type { Corner, GridImage } from "#lib/forecast-grid.js";
import type { ForecastGrids, ForecastRecords } from "#lib/forecast.js";
import {
  ARRIVAL_RAMP,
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
import { STATIONS } from "#lib/stations.js";

const STATION_NAMES = new Set(STATIONS.map((station) => station.name));

export type ForecastLayer = "height" | "arrival" | "surface";

export interface ForecastSource {
  /** The forecast model's station records; a DHN run has none, and the map draws no stations. */
  records: ForecastRecords | null;
  /** Null while the grids download. */
  grids: ForecastGrids | null;
  /** The run's sea-surface snapshots, fetched only when the reader opens them. Null when the run kept none. */
  frames: { header: FramesHeader; load: () => Promise<Frames> } | null;
}

// About eight frames a second: a two-hour run of 5-minute frames plays in three seconds, a long
// one of 120 frames in fifteen. The last frame holds a beat before the loop starts again.
const FRAME_MS = 125;

/**
 * What a forecast map shows: the chosen layer painted as an image, its stations, and the
 * reading under the pointer. The map and the key that steers it read one instance, so a
 * page can place them apart. Construct it during a component's initialisation.
 */
export class ForecastView {
  layer = $state<ForecastLayer>("height");
  surface = $state<Frames | null>(null);
  surfaceError = $state<string | null>(null);
  frame = $state(0);
  playing = $state(false);
  heightTop = $state(0);
  arrivalTop = $state(0);
  pointer = $state<Corner | null>(null);

  readonly #source: () => ForecastSource;
  #requested = false;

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

    // Heights: a few cells near the source dwarf the coast, so the scale tops at the 99.5th
    // percentile and the reader can raise it. Arrivals: the slider is a clock, and cells the
    // wave reaches later stay clear.
    $effect.pre(() => {
      const grids = this.grids;
      if (!grids) return;
      this.heightTop = Math.max(gridQuantile(grids.height, 0.995), 0.01);
      this.arrivalTop = gridMax(grids.arrival);
    });
  }

  async #loadSurface(load: () => Promise<Frames>) {
    try {
      this.surface = await load();
      this.playing = !prefersReducedMotion.current;
    } catch (failure) {
      this.surfaceError = failure instanceof Error ? failure.message : String(failure);
    }
  }

  get records() {
    return this.#source().records;
  }

  get grids() {
    return this.#source().grids;
  }

  get frames() {
    return this.#source().frames;
  }

  readonly heightMax = $derived(this.grids ? gridMax(this.grids.height) : 0);
  readonly arrivalMax = $derived(this.grids ? gridMax(this.grids.arrival) : 0);

  readonly #surfaceRows = $derived(this.surface ? mercatorRows(this.surface.header) : null);
  readonly surfaceTime = $derived(this.surface ? this.surface.header.time[this.frame] : 0);
  readonly #frameTopByte = $derived(this.surface ? frameTop(this.surface, this.frame) : 2);
  readonly frameMetres = $derived(
    this.surface ? topMetres(this.surface.header, this.#frameTopByte) : 0,
  );

  readonly grid = $derived(
    this.grids && this.layer !== "surface"
      ? this.layer === "height"
        ? this.grids.height
        : this.grids.arrival
      : null,
  );
  readonly top = $derived(this.layer === "height" ? this.heightTop : this.arrivalTop);
  readonly ramp = $derived(this.layer === "height" ? HEIGHT_RAMP : ARRIVAL_RAMP);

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
    const pixels =
      this.layer === "height"
        ? paintGrid(grid, { ramp: this.ramp, top: this.top, fade: [fadeTo / 4, fadeTo] })
        : paintGrid(grid, { ramp: this.ramp, top: this.top, clearAbove: true });
    return {
      image: new ImageData(pixels, grid.header.width, grid.header.height),
      corners: gridCorners(grid.header),
    };
  });

  readonly points = $derived(
    this.records?.stations.stations.map((s) => ({
      name: s.name,
      lat: s.lat,
      lon: s.lon,
      own: !STATION_NAMES.has(s.name),
    })) ?? [],
  );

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
    return value === null ? "Sin dato" : this.show(value);
  });

  show(value: number): string {
    return this.layer === "height" ? formatHeight(value) : formatDuration(value / 60);
  }
}
