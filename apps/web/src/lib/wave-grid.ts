import { RIPPLE_SPEED, type Ripple, cellLight, liveRipples } from "#lib/wavefront.js";

const CELL = 22;
const GAP = 4;
// A new epicentre every 1.4 s keeps two or three rings on screen at once.
const SPAWN_EVERY = 1.4;

/** The hero's lattice of squares, lit by rings spreading from epicentres. */
export class WaveGrid {
  #node: HTMLCanvasElement;
  #context: CanvasRenderingContext2D;
  #width = 0;
  #height = 0;
  #ink = "#000";
  #tide = "#1d8fd6";
  #ripples: Ripple[] = [];
  #frame = 0;
  #nextSpawn = 0;
  #start = performance.now();

  constructor(node: HTMLCanvasElement, context: CanvasRenderingContext2D) {
    this.#node = node;
    this.#context = context;
    this.readColors();
    this.resize();
  }

  clock(): number {
    return (performance.now() - this.#start) / 1000;
  }

  readColors(): void {
    const style = getComputedStyle(this.#node);
    this.#ink = style.getPropertyValue("--ink").trim() || this.#ink;
    this.#tide = style.getPropertyValue("--tide-100").trim() || this.#tide;
  }

  resize(): void {
    const ratio = Math.min(devicePixelRatio, 2);
    this.#width = this.#node.clientWidth;
    this.#height = this.#node.clientHeight;
    this.#node.width = Math.round(this.#width * ratio);
    this.#node.height = Math.round(this.#height * ratio);
    this.#context.setTransform(ratio, 0, 0, ratio, 0, 0);
  }

  draw(now: number): void {
    const context = this.#context;
    context.clearRect(0, 0, this.#width, this.#height);
    const columns = Math.ceil(this.#width / CELL);
    const rows = Math.ceil(this.#height / CELL);
    // Centre the lattice so its seams fall the same on both sides.
    const left = (this.#width - columns * CELL) / 2;
    for (let row = 0; row < rows; row++) {
      for (let column = 0; column < columns; column++) {
        this.#drawCell(left + column * CELL + GAP / 2, row * CELL + GAP / 2, now);
      }
    }
    context.globalAlpha = 1;
  }

  #drawCell(x: number, y: number, now: number): void {
    const context = this.#context;
    const size = CELL - GAP;
    const light = cellLight(x + size / 2, y + size / 2, this.#ripples, now);
    context.globalAlpha = 0.05;
    context.fillStyle = this.#ink;
    context.fillRect(x, y, size, size);
    if (light <= 0.02) return;
    context.globalAlpha = light * 0.85;
    context.fillStyle = this.#tide;
    context.fillRect(x, y, size, size);
  }

  /** Starts a ring at (x, y); by default somewhere in the upper band, where the headline leaves the sea open. */
  spawn(
    now: number,
    x = Math.random() * this.#width,
    y = Math.random() * this.#height * 0.7,
  ): void {
    this.#ripples = [...liveRipples(this.#ripples, now), { x, y, born: now }];
  }

  /** Starts a ring under a pointer given in viewport coordinates. */
  spawnAt(clientX: number, clientY: number): void {
    const box = this.#node.getBoundingClientRect();
    this.spawn(this.clock(), clientX - box.left, clientY - box.top);
  }

  /** The reduced-motion frame: one ring, held still, so the grid still reads as the sea. */
  drawStill(): void {
    this.#ripples = [{ x: this.#width / 2, y: this.#height * 0.35, born: 0 }];
    this.draw((Math.min(this.#width, this.#height) * 0.45) / RIPPLE_SPEED);
  }

  /** The first ring rises from behind the headline the moment the page opens. */
  open(): void {
    this.spawn(0, this.#width / 2, this.#height * 0.4);
    this.#nextSpawn = 0.9;
  }

  play(): void {
    this.pause();
    this.#frame = requestAnimationFrame(this.#tick);
  }

  pause(): void {
    cancelAnimationFrame(this.#frame);
  }

  #tick = (): void => {
    const now = this.clock();
    if (now >= this.#nextSpawn) {
      this.spawn(now);
      this.#nextSpawn = now + SPAWN_EVERY * (0.7 + Math.random() * 0.6);
    }
    this.draw(now);
    this.#frame = requestAnimationFrame(this.#tick);
  };
}
