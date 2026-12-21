import { describe, expect, it } from "vitest";

import { completePoints, completeQuake, formProblems } from "./new-run";
import type { EarthquakeForm } from "./schema/earthquake";

const PORT = { name: "Muelle", lat: -12.1, lon: -77.1 };
const UNFINISHED = { name: "", lat: Number.NaN, lon: -77 };

const QUAKE: EarthquakeForm = {
  magnitude: 8,
  depth: 10,
  latitude: -20.5,
  longitude: -70.5,
  datetime: "2026-10-09T23:30",
  points: [],
};

describe("form problems", () => {
  it("lists the first error of each input in the form's order, with the input it links to", () => {
    const problems = formProblems(
      {
        points: { 1: { lon: ["Longitud"], name: ["Nombre"] } },
        terrain: ["Terreno"],
        magnitude: ["Falta", "Otra"],
        model: ["Modelo"],
      },
      2,
    );
    expect(problems).toEqual([
      { id: "magnitude", text: "Falta" },
      { id: "model-forecast", text: "Modelo" },
      { id: "terrain-deltadtm", text: "Terreno" },
      { id: "point-1-name", text: "Nombre" },
      { id: "point-1-lon", text: "Longitud" },
    ]);
  });
});

describe("the quake to estimate", () => {
  it("leaves out a point still being typed", () => {
    expect(completePoints([PORT, UNFINISHED])).toEqual([PORT]);
    expect(completeQuake({ ...QUAKE, points: [PORT, UNFINISHED] })?.points).toEqual([PORT]);
  });

  it("drops the points when two share a name", () => {
    expect(completeQuake({ ...QUAKE, points: [PORT, PORT] })?.points).toEqual([]);
  });

  it("is missing while the quake's own fields are incomplete", () => {
    expect(completeQuake({ ...QUAKE, magnitude: Number.NaN })).toBeNull();
  });
});
