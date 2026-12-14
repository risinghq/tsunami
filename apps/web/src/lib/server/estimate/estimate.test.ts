import { readFile } from "node:fs/promises";

import { beforeAll, describe, expect, it } from "vitest";

// The answers of the calculator that a simulation uses.
import references from "../../../../../../packages/tsdhn/tests/data/estimates.json" with { type: "json" };
import { estimateFrom } from "./estimate.js";
import { type ModelData, readModelData } from "./model-data.js";

const MODEL = new URL("../../../../../../model/", import.meta.url);

async function modelFile(name: string): Promise<ArrayBuffer> {
  return new Uint8Array(await readFile(new URL(name, MODEL))).buffer;
}

/** Numbers to nine significant digits: the two languages round the last bits differently. */
function rounded(value: unknown): unknown {
  return JSON.parse(
    JSON.stringify(value, (_, item: unknown) =>
      typeof item === "number" ? Number(item.toPrecision(9)) : item,
    ),
  );
}

describe("the estimate", () => {
  let model: ModelData;
  beforeAll(async () => {
    model = await readModelData({
      bathymetry: await modelFile("pacifico.mat"),
      coast: await modelFile("maper1.mat"),
      mechanisms: await readFile(new URL("mecfoc.dat", MODEL), "utf8"),
    });
  });

  it.each(references)("matches the engine's calculator: $name", ({ input, estimate }) => {
    expect(rounded(estimateFrom(input, model))).toEqual(rounded(estimate));
  });
});
