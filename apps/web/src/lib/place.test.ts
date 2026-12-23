import { describe, expect, it } from "vitest";

import { spanishPlace } from "./place.js";

describe("a USGS place in Spanish", () => {
  it.each([
    ["54 km WNW of Pisco, Peru", "54 km al ONO de Pisco, Perú"],
    ["East of Hokkaido, Japan", "al este de Hokkaido, Japón"],
    ["off the east coast of Honshu, Japan", "frente a la costa este de Honshu, Japón"],
    ["near the coast of southern Peru", "cerca de la costa de southern Peru"],
    ["south of the Fiji Islands", "al sur de Fiyi"],
    ["Kuril Islands", "islas Kuriles"],
    ["Vanuatu region", "región de Vanuatu"],
    ["frente a Pisco, Perú", "frente a Pisco, Perú"],
  ])("%s", (place, spanish) => {
    expect(spanishPlace(place)).toBe(spanish);
  });
});
