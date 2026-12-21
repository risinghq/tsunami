import { describe, expect, it, vi } from "vitest";

import { type ParsedPoint, PointRows } from "./point-rows.svelte";

const POINTS = ["Uno", "Dos", "Tres"].map((name, i) => ({ name, lat: -12 - i, lon: -77 }));

const listener = () => vi.fn<(points: ParsedPoint[]) => void>();

describe("point rows", () => {
  it("opens with the stored values as text and reports what was typed as numbers", () => {
    const onchange = listener();
    const points = new PointRows(POINTS.slice(0, 1), onchange);
    expect(points.rows).toEqual([{ name: "Uno", lat: "-12", lon: "-77" }]);

    points.rows[0] = { name: "Uno", lat: "12,5 S", lon: "" };
    points.sync();
    expect(onchange).toHaveBeenLastCalledWith([{ name: "Uno", lat: -12.5, lon: null }]);

    points.add();
    expect(onchange.mock.lastCall?.[0]).toHaveLength(2);
  });

  it.each([
    ["the picked row", 1, null],
    ["a row before it", 0, 0],
    ["a row after it", 2, 1],
  ])("keeps the pick on its row after removing %s", (_name, removed, expected) => {
    const points = new PointRows(POINTS, listener());
    points.togglePicking(1);
    points.remove(removed);
    expect(points.picking).toBe(expected);
    expect(points.rows).toHaveLength(2);
  });

  it("takes one tap for the picked row and leaves the next to the epicentre", () => {
    const onchange = listener();
    const points = new PointRows(POINTS.slice(0, 1), onchange);
    const at = { lat: -13.123456, lon: -76.5 };
    expect(points.place(at)).toBe(false);

    points.togglePicking(0);
    expect(points.place(at)).toBe(true);
    expect(onchange).toHaveBeenLastCalledWith([{ name: "Uno", lat: -13.1235, lon: -76.5 }]);
    expect(points.place(at)).toBe(false);

    points.togglePicking(0);
    points.togglePicking(0);
    expect(points.picking).toBeNull();
  });
});
