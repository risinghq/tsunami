import { json } from "@sveltejs/kit";

import { DOC_SECTIONS } from "#lib/docs.js";
import { docEntries } from "#lib/docs-search.js";

import type { RequestHandler } from "./$types";

const SOURCES = import.meta.glob<string>("../**/+page.svelte", {
  query: "?raw",
  import: "default",
  eager: true,
});

const entries = DOC_SECTIONS.flatMap((section) =>
  section.pages.flatMap((page) =>
    docEntries(page, SOURCES[`..${page.href.slice("/docs".length)}/+page.svelte`] ?? ""),
  ),
);

export const GET: RequestHandler = () =>
  json(entries, { headers: { "cache-control": "public, max-age=600" } });
