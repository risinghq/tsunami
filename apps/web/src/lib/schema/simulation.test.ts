import { describe, expect, it } from "vitest";

import { COASTS } from "#lib/coasts.js";
import { defaultEarthquake } from "#lib/schema/earthquake.js";
import {
  type SimulationForm,
  simulationFromEarthquake,
  simulationFromInput,
  simulationSchema,
  toSimulationInput,
} from "#lib/schema/simulation.js";

function form(changes: Partial<SimulationForm> = {}): SimulationForm {
  const earthquake = defaultEarthquake(new Date("2026-03-01T10:00:00Z"));
  return { ...simulationFromEarthquake(earthquake), ...changes };
}

const wrongFields = (values: SimulationForm) =>
  simulationSchema.safeParse(values).error?.issues.map((issue) => issue.path.join(".")) ?? [];

describe("the coast to flood", () => {
  it("accepts every elevation model a coast has, and no coast at all", () => {
    expect(wrongFields(form())).toEqual([]);
    for (const { id, terrains } of COASTS) {
      for (const terrain of terrains) {
        expect(wrongFields(form({ coast: id, terrain }))).toEqual([]);
      }
    }
  });

  it("refuses an elevation model the coast does not have", () => {
    expect(wrongFields(form({ coast: "chimbote", terrain: "gem15" }))).toEqual(["terrain"]);
    expect(wrongFields(form({ coast: "callao", terrain: null }))).toEqual(["terrain"]);
    expect(wrongFields(form({ coast: "lima", terrain: "deltadtm" }))).toEqual(["coast"]);
  });

  it("refuses an epicentre one ocean grid cannot hold with the coast", () => {
    const flood = { coast: "callao", terrain: "deltadtm" };
    // Maule fits. Tohoku, across the antimeridian, does not.
    expect(wrongFields(form({ ...flood, latitude: -36.1, longitude: -72.9 }))).toEqual([]);
    expect(wrongFields(form({ ...flood, latitude: 38.3, longitude: 142.4 }))).toEqual(["coast"]);
  });

  it("is sent with a forecast and comes back when the run is repeated", () => {
    const values = form({ coast: "pisco", terrain: "glo30" });
    const input = toSimulationInput(values);
    expect(input.flood).toEqual({ coast: "pisco", terrain: "glo30", datum: "mhw" });
    expect(simulationFromInput(input, "forecast")).toEqual(values);
  });

  it("repeats a run that names no sea level at the mean one it used", () => {
    const { flood: _, ...input } = toSimulationInput(form());
    const flood = { coast: "pisco", terrain: "glo30" };
    expect(simulationFromInput({ ...input, flood }, "forecast").datum).toBe("msl");
  });

  it("is ignored by the model that cannot flood", () => {
    const values = form({ model: "legacy", coast: "chimbote", terrain: "gem15" });
    expect(wrongFields(values)).toEqual([]);
    expect(toSimulationInput(values).flood).toBeUndefined();
  });
});
