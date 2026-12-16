import type { Corner, GridImage } from "#lib/forecast-grid.js";
import { gridCorners, gridMax, paintGrid, valueAt } from "#lib/forecast-grid.js";
import {
  formatAcceleration,
  formatIntensity,
  INTENSITY_RAMP,
  INTENSITY_TOP,
  type QuakeLayer,
  type QuakeLayerData,
  type QuakeStation,
  SHAKING_RAMP,
} from "#lib/quakes.js";

export interface QuakeSource {
  layer: QuakeLayer | null;
  /** The chosen layer's grid, or null while it loads. */
  data: QuakeLayerData | null;
  /** The layer's stations, which come with the page and show before the grid. */
  stations: readonly QuakeStation[];
}

/**
 * What a shaking map shows: the chosen layer painted as an image, the stations, and the reading
 * under the pointer. The page hands the image to the map and the key reads the rest, so the two
 * can sit apart. Construct it during a component's initialisation.
 */
export class QuakeView {
  pointer = $state<Corner | null>(null);

  readonly #source: () => QuakeSource;

  constructor(source: () => QuakeSource) {
    this.#source = source;
  }

  get #data() {
    return this.#source().data;
  }

  get #layer() {
    return this.#source().layer;
  }

  get #stations() {
    return this.#source().stations;
  }

  readonly intensity = $derived(this.#layer?.grid === "mmi");
  readonly ramp = $derived(this.intensity ? INTENSITY_RAMP : SHAKING_RAMP);

  // Intensity has a fixed scale, so maps of two events compare by colour. Acceleration spans
  // orders of magnitude between events, so its scale tops at the event's own peak.
  readonly top = $derived.by(() => {
    const data = this.#data;
    if (!data) return 1;
    return this.intensity ? INTENSITY_TOP : Math.max(gridMax(data.grid), 1e-6);
  });

  readonly loaded = $derived(this.#data !== null);

  readonly image = $derived.by((): GridImage | null => {
    const data = this.#data;
    if (!data) return null;
    // Shaking up to "weak" (MMI III), or a few percent of the peak, fades out, so the map shows
    // where the quake was felt instead of the grid's box.
    const fade: [number, number] = this.intensity ? [2, 3.5] : [0.03 * this.top, 0.15 * this.top];
    const pixels = paintGrid(data.grid, { ramp: this.ramp, top: this.top, fade, alpha: 230 });
    return {
      image: new ImageData(pixels, data.grid.header.width, data.grid.header.height),
      corners: gridCorners(data.grid.header),
    };
  });

  readonly points = $derived(this.#stations.map((s) => ({ lat: s.lat, lon: s.lon })));

  readonly readout = $derived.by(() => {
    const data = this.#data;
    if (!this.pointer || !data) return null;
    const value = valueAt(data.grid, this.pointer.lon, this.pointer.lat);
    return value === null ? "Sin dato" : this.show(value);
  });

  show(value: number): string {
    return this.intensity
      ? `${formatIntensity(value)} (${value.toFixed(1)})`
      : formatAcceleration(value);
  }
}
