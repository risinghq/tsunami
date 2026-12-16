import { describe, expect, it } from "vitest";

import { docAt, headingId } from "./docs";

describe("docAt", () => {
  it("finds a page and its neighbours in reading order", () => {
    const { page, previous, next } = docAt("/docs/datos-del-sismo");
    expect(page?.title).toBe("Datos del sismo");
    expect(previous?.href).toBe("/docs/primeros-pasos");
    expect(next?.href).toBe("/docs/modelos");
  });

  it("has no previous page at the start and no next page at the end", () => {
    expect(docAt("/docs").previous).toBeNull();
    expect(docAt("/docs/preguntas").next).toBeNull();
  });

  it("ignores a trailing slash and knows no unlisted page", () => {
    expect(docAt("/docs/modelos/").page?.title).toBe("Modelos");
    expect(docAt("/docs/otra").page).toBeNull();
  });
});

describe("headingId", () => {
  it.each([
    ["Fecha y hora", "fecha-y-hora"],
    ["¿Por qué una simulación espera?", "por-que-una-simulacion-espera"],
    ["Límites del cálculo (DHN)", "limites-del-calculo-dhn"],
  ])("turns %s into %s", (text, id) => {
    expect(headingId(text)).toBe(id);
  });
});
