import { describe, expect, it } from "vitest";

import { runFiles } from "./run-outputs";

describe("runFiles", () => {
  it("puts the maps first, in reading order, and the rest in the run's order", () => {
    const files = runFiles(["runtime", "mareogram", "max_height_map", "input"]);
    expect(files.main.map((file) => file.name)).toEqual(["max_height_map", "mareogram"]);
    expect(files.other).toEqual([
      { name: "runtime", label: "Entorno de ejecución", kind: "JSON" },
      { name: "input", label: "Datos de entrada", kind: "JSON" },
    ]);
  });

  it("still offers a file it has no label for", () => {
    expect(runFiles(["new_output"]).other).toEqual([
      { name: "new_output", label: "new_output", kind: "" },
    ]);
  });
});
