import { type DocPage, headingId } from "./docs";

/** One heading of a guide page and the text under it, up to the next heading. */
export interface DocEntry {
  href: string;
  page: string;
  /** Empty for the text above the page's first heading. */
  heading: string;
  text: string;
}

export interface DocHit extends DocEntry {
  excerpt: string;
}

const HEADING = /<h[23](?:\s+[^>]*?)?>[\s\S]*?<\/h[23]>/gu;
const ENTITIES: Readonly<Record<string, string>> = {
  "&lt;": "<",
  "&gt;": ">",
  "&amp;": "&",
  "&nbsp;": " ",
};

function plain(markup: string): string {
  return markup
    .replace(/<[^>]+>/gu, " ")
    .replace(/\{[^{}]*\}/gu, " ")
    .replace(/&(?:lt|gt|amp|nbsp);/gu, (entity) => ENTITIES[entity])
    .replace(/\s+/gu, " ")
    .replace(/ (?=[.,;:)])/gu, "")
    .trim();
}

/** Splits a guide page's Svelte source at its headings. Links use the ids the docs layout gives them. */
export function docEntries(page: DocPage, source: string): DocEntry[] {
  const markup = source.replace(/<(script|style)[\s\S]*?<\/\1>/gu, "");
  const headings = [...markup.matchAll(HEADING)];
  const entries: DocEntry[] = [
    {
      href: page.href,
      page: page.title,
      heading: "",
      text: plain(markup.slice(0, headings[0]?.index)),
    },
  ];
  for (const [index, match] of headings.entries()) {
    const heading = plain(match[0]);
    // A heading filled in by a loop has no text to find.
    if (!heading) continue;
    const id = /^<h[23][^>]*\sid="([^"]+)"/u.exec(match[0])?.[1] ?? headingId(heading);
    const text = plain(markup.slice(match.index + match[0].length, headings[index + 1]?.index));
    entries.push({ href: `${page.href}#${id}`, page: page.title, heading, text });
  }
  return entries;
}

/** Lower case without accents. Keeps the length, so an index in the result is one in the original. */
function fold(text: string): string {
  return Array.from(text, (letter) => letter.normalize("NFD").charAt(0).toLowerCase()).join("");
}

function score(entry: DocEntry, terms: readonly string[]): number {
  const heading = fold(entry.heading);
  const page = fold(entry.page);
  const text = fold(entry.text);
  let total = 0;
  for (const term of terms) {
    if (heading.includes(term)) total += 6;
    else if (page.includes(term)) total += entry.heading ? 2 : 8;
    else if (text.includes(term)) total += 1;
    else return 0;
  }
  return total;
}

function excerpt(text: string, terms: readonly string[]): string {
  const folded = fold(text);
  const at = Math.max(
    0,
    Math.min(
      ...terms.map((term) => folded.indexOf(term)).filter((index) => index >= 0),
      text.length,
    ),
  );
  const start = at < 50 || at === text.length ? 0 : text.indexOf(" ", at - 40) + 1;
  const end = start + 130 >= text.length ? text.length : text.lastIndexOf(" ", start + 130);
  return `${start > 0 ? "… " : ""}${text.slice(start, end)}${end < text.length ? " …" : ""}`;
}

/** The entries that hold every word of the query, best match first. */
export function searchDocs(entries: readonly DocEntry[], query: string, limit = 8): DocHit[] {
  const terms = fold(query).split(/\s+/u).filter(Boolean);
  if (terms.length === 0) return [];
  return entries
    .map((entry) => ({ entry, score: score(entry, terms) }))
    .filter((hit) => hit.score > 0)
    .toSorted((a, b) => b.score - a.score)
    .slice(0, limit)
    .map(({ entry }) => ({ ...entry, excerpt: excerpt(entry.text, terms) }));
}
