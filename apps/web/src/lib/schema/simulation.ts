import { z } from "zod";

import { earthquakeSchema } from "#lib/schema/earthquake.js";
import { MODELS } from "#lib/schema/model.js";

/** The new-simulation form: the earthquake and the model that runs it. */
export const simulationSchema = earthquakeSchema.extend({
  model: z.enum(MODELS, { error: "Elija un modelo" }),
});

export type SimulationForm = z.infer<typeof simulationSchema>;
