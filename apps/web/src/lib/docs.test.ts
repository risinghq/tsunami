import { isHttpError, isRedirect } from "@sveltejs/kit";
import { describe, expect, it } from "vitest";

import { load } from "../routes/(site)/docs/[slug]/+page.server";
import { docAt, headingId, MOVED_DOCS } from "./docs";

describe("docAt", () => {
  it("finds a page and its neighbours in reading order", () => {
    const { page, previous, next } = docAt("/docs/datos-del-sismo");
    expect(page?.title).toBe("Datos del sismo");
    expect(previous?.href).toBe("/docs/conceptos");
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

describe("moved pages", () => {
  async function visit(slug: string) {
    try {
      await load({ params: { slug } } as Parameters<typeof load>[0]);
    } catch (caught) {
      return caught;
    }
    return undefined;
  }

  it.each(Object.entries(MOVED_DOCS))("sends /docs/%s on to %s", async (slug, target) => {
    const caught = await visit(slug);
    expect(isRedirect(caught) && [caught.status, caught.location]).toEqual([308, target]);
    expect(docAt(target.split("#")[0]).page, "the target is a listed page").not.toBeNull();
  });

  it("answers 404 for a slug that never existed", async () => {
    const caught = await visit("otra");
    expect(isHttpError(caught) && caught.status).toBe(404);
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
