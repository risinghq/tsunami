import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { isLand, seaView, toPlace } from "./pacific";
import { RUN_HOURS, SeaGrid, waveLight } from "./sea-grid";

interface Fill {
  style: string;
  alpha: number;
  x: number;
  y: number;
}

const WIDTH = 600;
const HEIGHT = 420;
const CELLS = 60 * 42;
const PISCO = { lat: -13.4, lon: -76.6 };
const view = seaView(HEIGHT, { north: 4, south: -38, lon: -70, x: 400 });

let colors: Record<string, string>;
let now: number;

beforeEach(() => {
  colors = { "--ink": "#111", "--tide-100": "#0af" };
  now = 0;
  vi.spyOn(performance, "now").mockImplementation(() => now);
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
  const fills: Fill[] = [];
  const setTransform = vi.fn();
  const context = {
    fillStyle: "",
    globalAlpha: 1,
    clearRect() {},
    fillRect(x: number, y: number) {
      fills.push({ style: context.fillStyle, alpha: context.globalAlpha, x, y });
    },
    setTransform,
  };
  const node = { clientWidth: WIDTH, clientHeight: HEIGHT, width: 0, height: 0 };
  const grid = new SeaGrid(
    node as unknown as HTMLCanvasElement,
    context as unknown as CanvasRenderingContext2D,
    PISCO,
  );
  grid.resize(view);
  return { grid, node, fills, setTransform };
}

const lit = (fills: Fill[]) => fills.filter((fill) => fill.style === "#0af");
const placeOf = (fill: Fill) => toPlace(view, fill.x + 3.5, fill.y + 3.5);

describe("waveLight", () => {
  it("leaves the sea still ahead of the first wave and lights it at the front", () => {
    expect(waveLight(800, 1)).toBe(0);
    expect(waveLight(780, 1)).toBeGreaterThan(0.8);
  });

  it("fades out by the end of the run", () => {
    expect(waveLight(0, RUN_HOURS)).toBeCloseTo(0);
  });
});

describe("SeaGrid", () => {
  it("draws land darker than the sea before the wave starts", () => {
    const { grid, fills } = setup();
    grid.draw(0);
    expect(fills.filter((fill) => fill.style === "#111")).toHaveLength(CELLS);
    const alphas = (land: boolean) =>
      new Set(fills.filter((fill) => isLand(placeOf(fill)) === land).map(({ alpha }) => alpha));
    expect([...alphas(true)]).toEqual([0.16]);
    expect([...alphas(false)]).toEqual([0.05]);
  });

  it("keeps the wave in the Pacific", () => {
    const { grid, fills } = setup();
    grid.draw(5);
    const places = lit(fills).map(placeOf);
    expect(places.length).toBeGreaterThan(100);
    expect(places.some(isLand)).toBe(false);
    // The Atlantic off Uruguay is within the wave's reach, and in view.
    expect(places.some(({ lat, lon }) => lat < -30 && lon > -60)).toBe(false);
  });

  it("starts the run again from a new epicentre", () => {
    const { grid, fills } = setup();
    now = 2000;
    expect(grid.hours()).toBe(3);
    grid.strike({ lat: -30, lon: -85 });
    expect(grid.hours()).toBe(0);
    grid.draw(0.5);
    for (const { lat, lon } of lit(fills).map(placeOf)) {
      expect(Math.hypot(lat + 30, lon + 85)).toBeLessThan(5);
    }
  });

  it("draws only what changed, until the colours do", () => {
    const { grid, fills } = setup();
    grid.draw(0);
    fills.length = 0;
    grid.draw(0);
    expect(fills.length).toBeLessThan(5);
    fills.length = 0;
    colors["--ink"] = "#eee";
    grid.readColors();
    grid.draw(0);
    expect(fills.filter((fill) => fill.style === "#eee")).toHaveLength(CELLS);
  });

  it("holds one frame with waves for reduced motion", () => {
    const { grid, fills } = setup();
    grid.drawStill();
    expect(lit(fills).length).toBeGreaterThan(0);
  });

  it("sizes the backing store to the screen, at most twice the CSS size", () => {
    vi.stubGlobal("devicePixelRatio", 3);
    const { node, setTransform } = setup();
    expect([node.width, node.height]).toEqual([1200, 840]);
    expect(setTransform).toHaveBeenLastCalledWith(2, 0, 0, 2, 0, 0);
  });

  it("reports the hour of each frame while playing and stops when paused", () => {
    const frames: FrameRequestCallback[] = [];
    vi.stubGlobal("requestAnimationFrame", (callback: FrameRequestCallback) =>
      frames.push(callback),
    );
    const cancel = vi.fn();
    vi.stubGlobal("cancelAnimationFrame", cancel);
    const { grid } = setup();
    const onHour = vi.fn<(hours: number) => void>();
    grid.play(onHour);
    now = 1000;
    frames[0](0);
    expect(onHour).toHaveBeenLastCalledWith(1.5);
    grid.pause();
    expect(cancel).toHaveBeenLastCalledWith(2);
  });
});
