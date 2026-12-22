import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { WaveGrid } from "./wave-grid";

interface Fill {
  style: string;
  alpha: number;
  x: number;
  y: number;
}

const CELL = 12;
const SIZE = 9;

function fakeContext() {
  const fills: Fill[] = [];
  const transforms: number[][] = [];
  const context = {
    fillStyle: "",
    globalAlpha: 1,
    clearRect() {},
    fillRect(x: number, y: number) {
      fills.push({ style: context.fillStyle, alpha: context.globalAlpha, x, y });
    },
    setTransform(...args: number[]) {
      transforms.push(args);
    },
  };
  return { context: context as unknown as CanvasRenderingContext2D, fills, transforms };
}

function fakeCanvas(width = 220, height = 110) {
  return {
    clientWidth: width,
    clientHeight: height,
    width: 0,
    height: 0,
    getBoundingClientRect: () => ({ left: 100, top: 50 }),
  } as unknown as HTMLCanvasElement;
}

let colors: Record<string, string>;
let now: number;

beforeEach(() => {
  colors = { "--ink": "#111", "--tide-100": "#0af" };
  now = 0;
  vi.spyOn(performance, "now").mockImplementation(() => now);
  vi.spyOn(Math, "random").mockReturnValue(0.5);
  vi.stubGlobal("devicePixelRatio", 1);
  vi.stubGlobal("getComputedStyle", () => ({
    getPropertyValue: (name: string) => colors[name] ?? "",
  }));
});

afterEach(() => {
  vi.restoreAllMocks();
  vi.unstubAllGlobals();
});

function setup() {
  const node = fakeCanvas();
  const fake = fakeContext();
  return { node, ...fake, grid: new WaveGrid(node, fake.context) };
}

const lit = (fills: Fill[]) => fills.filter((fill) => fill.style === "#0af");
const centre = (fill: Fill) => ({ x: fill.x + SIZE / 2, y: fill.y + SIZE / 2 });

describe("WaveGrid", () => {
  it("draws the whole lattice faint in ink while the sea is still", () => {
    const { grid, fills } = setup();
    grid.draw(0);
    expect(fills).toHaveLength(19 * 10);
    expect(fills.every((fill) => fill.style === "#111" && fill.alpha === 0.05)).toBe(true);
  });

  it("returns a cell to ink once its ring has passed, then leaves it alone", () => {
    const { grid, fills } = setup();
    grid.open();
    grid.draw(0.2);
    const passed = lit(fills).length;
    fills.length = 0;
    grid.draw(60);
    expect(fills).toHaveLength(passed);
    expect(lit(fills)).toEqual([]);
    fills.length = 0;
    grid.draw(61);
    expect(fills).toEqual([]);
  });

  it("redraws the whole lattice in the new colours when the scheme changes", () => {
    const { grid, fills } = setup();
    grid.draw(0);
    fills.length = 0;
    colors["--ink"] = "#eee";
    grid.readColors();
    grid.draw(0);
    expect(fills).toHaveLength(19 * 10);
    expect(fills.every((fill) => fill.style === "#eee")).toBe(true);
  });

  it("lights cells at the ring's front and leaves the sea ahead of it still", () => {
    const { grid, fills } = setup();
    grid.open();
    grid.draw(0.2);
    const front = 0.2 * 280;
    const ring = lit(fills);
    expect(ring.length).toBeGreaterThan(0);
    for (const fill of ring) {
      const { x, y } = centre(fill);
      expect(Math.hypot(x - 110, y - 44)).toBeLessThan(front + CELL);
    }
  });

  it("holds one lit ring still for reduced motion", () => {
    const { grid, fills } = setup();
    grid.drawStill();
    expect(lit(fills).length).toBeGreaterThan(0);
  });

  it("starts a ring under the pointer, offset by the canvas position", () => {
    const opened = setup();
    opened.grid.open();
    opened.grid.draw(0.2);
    const pointed = setup();
    pointed.grid.spawnAt(100 + 110, 50 + 44);
    pointed.grid.draw(0.2);
    expect(lit(pointed.fills)).toEqual(lit(opened.fills));
  });

  it("falls back to its own colours when the page sets none", () => {
    colors = {};
    const { grid, fills } = setup();
    grid.drawStill();
    expect(fills[0].style).toBe("#000");
    expect(fills.some((fill) => fill.style === "#1d8fd6")).toBe(true);
  });

  it("sizes the backing store to the screen, at most twice the CSS size", () => {
    vi.stubGlobal("devicePixelRatio", 3);
    const { node, transforms } = setup();
    expect([node.width, node.height]).toEqual([440, 220]);
    expect(transforms.at(-1)).toEqual([2, 0, 0, 2, 0, 0]);
  });

  it("spawns rings on its own while playing and stops when paused", () => {
    const frames: FrameRequestCallback[] = [];
    vi.stubGlobal("requestAnimationFrame", (callback: FrameRequestCallback) =>
      frames.push(callback),
    );
    const cancel = vi.fn();
    vi.stubGlobal("cancelAnimationFrame", cancel);
    const { grid, fills } = setup();

    grid.play();
    now = 300;
    frames[0](0);
    now = 500;
    frames[1](0);
    expect(frames).toHaveLength(3);
    expect(lit(fills).length).toBeGreaterThan(0);

    grid.pause();
    expect(cancel).toHaveBeenLastCalledWith(3);
  });
});
