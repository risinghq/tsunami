import { z } from "zod";

import { coastById, isWithinReach } from "#lib/coasts.js";
import {
  DATUMS,
  type EarthquakeForm,
  earthquakeFromInput,
  type EarthquakeInput,
  earthquakeSchema,
  toEarthquakeInput,
} from "#lib/schema/earthquake.js";
import { type Model, MODELS } from "#lib/schema/model.js";

/** The new-simulation form: the earthquake, the model that runs it and the coast it may flood. */
export const simulationSchema = earthquakeSchema
  .extend({
    model: z.enum(MODELS, { error: "Elija un modelo" }),
    // Flat fields, so each has its own error in the form.
    coast: z.string().nullable().default(null),
    terrain: z.string().nullable().default(null),
    datum: z.enum(DATUMS, { error: "Elija un nivel del mar" }).default("mhw"),
  })
  .superRefine((values, ctx) => {
    // The form hides the coast from the model that cannot flood it.
    if (values.model !== "forecast" || values.coast === null) return;
    const coast = coastById(values.coast);
    if (!coast) {
      ctx.addIssue({ code: "custom", path: ["coast"], message: "Elija una costa de la lista" });
      return;
    }
    if (!isWithinReach(coast, { lat: values.latitude, lon: values.longitude })) {
      ctx.addIssue({
        code: "custom",
        path: ["coast"],
        message: `El epicentro está demasiado lejos para calcular la inundación en ${coast.name}`,
      });
    }
    if (values.terrain === null || !coast.terrains.includes(values.terrain)) {
      ctx.addIssue({
        code: "custom",
        path: ["terrain"],
        message: `Elija un modelo de elevación para ${coast.name}`,
      });
    }
  });

export type SimulationForm = z.infer<typeof simulationSchema>;

/** The form for a new source, with no coast chosen. A coast is planned for at high water. */
export function simulationFromEarthquake(values: EarthquakeForm): SimulationForm {
  return { ...values, model: "forecast", coast: null, terrain: null, datum: "mhw" };
}

/** The form for repeating a stored run. */
export function simulationFromInput(input: EarthquakeInput, model: Model): SimulationForm {
  return {
    ...earthquakeFromInput(input),
    model,
    coast: input.flood?.coast ?? null,
    terrain: input.flood?.terrain ?? null,
    datum: input.flood ? (input.flood.datum ?? "msl") : "mhw",
  };
}

export function toSimulationInput(values: SimulationForm): EarthquakeInput {
  const input = toEarthquakeInput(values);
  const { model, coast, terrain, datum } = values;
  if (model !== "forecast" || coast === null || terrain === null) return input;
  return { ...input, flood: { coast, terrain, datum } };
}
