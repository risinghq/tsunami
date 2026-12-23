import { type Place, type SeaView, isLand, kilometresBetween, toPlace } from "#lib/pacific.js";

const CELL = 10;
const GAP = 3;
const SEA_ALPHA = 0.05;
const LAND_ALPHA = 0.16;

/** The estimate's speed for a long path; `server/estimate/travel-times.ts` holds the rule. */
const WAVE_KM_PER_HOUR = 790;
const HOURS_PER_SECOND = 1.5;
/** A run ends here and the next one starts. */
export const RUN_HOURS = 9;
/** The run's hour that reduced motion shows, when the wave has reached every port. */
const STILL_HOURS = 2.5;

const CREST_EVERY_KM = 480;
const TRAIL_KM = 900;
/** Land this wide, in degrees, ends the Pacific: what lies east of it is another sea. */
const CONTINENT = 2;

/** How lit the sea is `km` from the epicentre at an hour of the run, 0 to 1. */
export function waveLight(km: number, hours: number): number {
  const behind = hours * WAVE_KM_PER_HOUR - km;
  // Ahead of the first wave the sea is still.
  if (behind < 0) return 0;
  const crest = 0.5 + 0.5 * Math.cos((2 * Math.PI * behind) / CREST_EVERY_KM);
  return crest ** 2 * Math.exp(-behind / TRAIL_KM) * (1 - hours / RUN_HOURS);
}

/** The landing's map: a lattice of squares, land dark and sea faint, lit by a tsunami's waves. */
export class SeaGrid {
  #node: HTMLCanvasElement;
  #context: CanvasRenderingContext2D;
  #view: SeaView = { scale: 1, origin: { lat: 0, lon: 0 } };
  #epicentre: Place;
  #columns = 0;
  #land: boolean[] = [];
  /** Each cell's distance to the epicentre in km; infinite where the wave does not go. */
  #distances: number[] = [];
  #pacific: boolean[] = [];
  /** The cells whose still look is on the canvas in the current size and colours. */
  #settled: boolean[] = [];
  #ink = "#000";
  #tide = "#1d8fd6";
  #frame = 0;
  #start = performance.now();

  constructor(node: HTMLCanvasElement, context: CanvasRenderingContext2D, epicentre: Place) {
    this.#node = node;
    this.#context = context;
    this.#epicentre = epicentre;
    this.readColors();
  }

  /** Hours since the earthquake, in the run on screen. */
  hours(): number {
    return (((performance.now() - this.#start) / 1000) * HOURS_PER_SECOND) % RUN_HOURS;
  }

  readColors(): void {
    const style = getComputedStyle(this.#node);
    this.#ink = style.getPropertyValue("--ink").trim() || this.#ink;
    this.#tide = style.getPropertyValue("--tide-100").trim() || this.#tide;
    this.#settled = [];
  }

  /** Fits the canvas to its element and the map to `view`. */
  resize(view: SeaView): void {
    const ratio = Math.min(devicePixelRatio, 2);
    const { clientWidth: width, clientHeight: height } = this.#node;
    this.#node.width = Math.round(width * ratio);
    this.#node.height = Math.round(height * ratio);
    this.#context.setTransform(ratio, 0, 0, ratio, 0, 0);
    this.#view = view;
    this.#columns = Math.ceil(width / CELL);
    this.#land = [];
    this.#pacific = [];
    const continent = (CONTINENT * view.scale) / CELL;
    for (let row = 0; row < Math.ceil(height / CELL); row++) {
      let run = 0;
      let crossed = false;
      for (let column = 0; column < this.#columns; column++) {
        const land = isLand(this.#placeOf(row, column));
        run = land ? run + 1 : 0;
        crossed ||= run >= continent;
        this.#land.push(land);
        this.#pacific.push(!land && !crossed);
      }
    }
    this.#measure();
    this.#settled = [];
  }

  /** Moves the epicentre and starts its run from the earthquake. */
  strike(epicentre: Place): void {
    this.#epicentre = epicentre;
    this.#start = performance.now();
    this.#measure();
  }

  draw(hours: number): void {
    this.#distances.forEach((km, index) => {
      const light = waveLight(km, hours);
      const lit = light > 0.02;
      // A still cell that is already on the canvas needs no work; most cells are still.
      if (!lit && this.#settled[index]) return;
      this.#drawCell(index, lit ? light : 0);
      this.#settled[index] = !lit;
    });
    this.#context.globalAlpha = 1;
  }

  /** The reduced-motion frame: the waves held still off the coast. */
  drawStill(): number {
    this.draw(STILL_HOURS);
    return STILL_HOURS;
  }

  /** Draws every frame, and reports the run's hour with each. */
  play(onHour: (hours: number) => void): void {
    this.pause();
    const tick = () => {
      const hours = this.hours();
      this.draw(hours);
      onHour(hours);
      this.#frame = requestAnimationFrame(tick);
    };
    this.#frame = requestAnimationFrame(tick);
  }

  pause(): void {
    cancelAnimationFrame(this.#frame);
  }

  #placeOf(row: number, column: number): Place {
    return toPlace(this.#view, (column + 0.5) * CELL, (row + 0.5) * CELL);
  }

  #measure(): void {
    this.#distances = this.#pacific.map((pacific, index) =>
      pacific
        ? kilometresBetween(
            this.#epicentre,
            this.#placeOf(Math.floor(index / this.#columns), index % this.#columns),
          )
        : Infinity,
    );
  }

  #drawCell(index: number, light: number): void {
    const context = this.#context;
    const left = (index % this.#columns) * CELL;
    const top = Math.floor(index / this.#columns) * CELL;
    const size = CELL - GAP;
    context.clearRect(left, top, CELL, CELL);
    context.globalAlpha = this.#land[index] ? LAND_ALPHA : SEA_ALPHA;
    context.fillStyle = this.#ink;
    context.fillRect(left + GAP / 2, top + GAP / 2, size, size);
    if (light === 0) return;
    context.globalAlpha = light * 0.9;
    context.fillStyle = this.#tide;
    context.fillRect(left + GAP / 2, top + GAP / 2, size, size);
  }
}
