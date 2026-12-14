import { read } from "$app/server";

import type { Preview } from "#lib/schema/compute.js";
import type { EarthquakeInput } from "#lib/schema/earthquake.js";

import coast from "../../../../../../model/maper1.mat?url";
import mechanisms from "../../../../../../model/mecfoc.dat?raw";
import bathymetry from "../../../../../../model/pacifico.mat?url";
import { estimateFrom } from "./estimate.js";
import { type ModelData, readModelData } from "./model-data.js";

let loading: Promise<ModelData> | undefined;

async function load(): Promise<ModelData> {
  const [bathymetryFile, coastFile] = await Promise.all([
    read(bathymetry).arrayBuffer(),
    read(coast).arrayBuffer(),
  ]);
  return readModelData({ bathymetry: bathymetryFile, coast: coastFile, mechanisms });
}

/** The model's data, read once per process. A failed read is tried again by the next request. */
function modelData(): Promise<ModelData> {
  loading ??= load().catch((error: unknown) => {
    loading = undefined;
    throw error;
  });
  return loading;
}

/** What the model expects of an earthquake before a simulation runs. */
export async function estimate(input: EarthquakeInput): Promise<Preview> {
  return estimateFrom(input, await modelData());
}
