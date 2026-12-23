import { describe, expect, it } from "vitest";

import { GET } from "../routes/docs/search.json/+server";
import { DOC_SECTIONS } from "./docs";
import { type DocEntry, searchDocs } from "./docs-search";

const response = await GET({} as Parameters<typeof GET>[0]);
const entries = (await response.json()) as DocEntry[];

describe("the guide's search", () => {
  it("indexes the text of every listed page", () => {
    for (const page of DOC_SECTIONS.flatMap((section) => section.pages)) {
      const own = entries.filter((entry) => entry.href.split("#")[0] === page.href);
      expect(own.map((entry) => entry.text).join(" ").length, page.href).toBeGreaterThan(200);
    }
  });

  it("finds a heading without its accents and links to it", () => {
    expect(searchDocs(entries, "inundacion costa")[0].href).toBe("/docs/modelos#inundacion");
  });

  it("finds words that only the text holds and shows them", () => {
    const [hit] = searchDocs(entries, "Dijkstra");
    expect(hit.href).toBe("/docs/teoria#4-la-hora-de-llegada");
    expect(hit.excerpt).toContain("Dijkstra");
  });

  it("needs every word of the query", () => {
    expect(searchDocs(entries, "Dijkstra zapato")).toEqual([]);
    expect(searchDocs(entries, "  ")).toEqual([]);
  });

  it("keeps markup out of the text", () => {
    // "jobs/<fecha y hora>" is text of the guide, so only real tags count.
    const markup = /<\/?(?:p|a|ul|li|code|pre|strong|table|t[rhd]|h\d|div)\b|class=|\{[#/@]/u;
    expect(entries.filter((entry) => markup.test(entry.text))).toEqual([]);
  });
});
