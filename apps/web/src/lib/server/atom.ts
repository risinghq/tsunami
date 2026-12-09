/** An Atom feed (RFC 4287), the format the public event pages publish. */

export interface AtomEntry {
  /** A permanent absolute URL; readers use it to tell entries apart. */
  id: string;
  title: string;
  link: string;
  published: string;
  /** When the entry last changed; readers show an entry again when it moves. */
  updated: string;
  summary: string;
}

export interface AtomFeed {
  title: string;
  subtitle: string;
  /** The feed's own URL, which is also its id. */
  self: string;
  /** The page the feed mirrors. */
  alternate: string;
  /** The source citation the data's licence asks for. */
  rights: string;
  entries: AtomEntry[];
}

const ESCAPES: Record<string, string> = {
  "&": "&amp;",
  "<": "&lt;",
  ">": "&gt;",
  '"': "&quot;",
  "'": "&apos;",
};

function escape(text: string): string {
  return text.replaceAll(/[&<>"']/gu, (char) => ESCAPES[char]);
}

/** RFC 3339 in UTC, as Atom requires. */
function stamp(when: string): string {
  return new Date(when).toISOString();
}

function entry({ id, title, link, published, updated, summary }: AtomEntry): string {
  return [
    "  <entry>",
    `    <id>${escape(id)}</id>`,
    `    <title>${escape(title)}</title>`,
    `    <link rel="alternate" type="text/html" href="${escape(link)}"/>`,
    `    <published>${stamp(published)}</published>`,
    `    <updated>${stamp(updated)}</updated>`,
    `    <summary>${escape(summary)}</summary>`,
    "  </entry>",
  ].join("\n");
}

/** The feed document. Its `updated` is the newest entry's, or `now` while it is empty. */
export function atomFeed(feed: AtomFeed, now = new Date()): string {
  const newest = feed.entries
    .map((item) => stamp(item.updated))
    .toSorted()
    .at(-1);
  return [
    '<?xml version="1.0" encoding="utf-8"?>',
    '<feed xmlns="http://www.w3.org/2005/Atom" xml:lang="es">',
    `  <id>${escape(feed.self)}</id>`,
    `  <title>${escape(feed.title)}</title>`,
    `  <subtitle>${escape(feed.subtitle)}</subtitle>`,
    `  <link rel="self" type="application/atom+xml" href="${escape(feed.self)}"/>`,
    `  <link rel="alternate" type="text/html" href="${escape(feed.alternate)}"/>`,
    `  <updated>${newest ?? now.toISOString()}</updated>`,
    `  <rights>${escape(feed.rights)}</rights>`,
    "  <author><name>Tsunami</name></author>",
    ...feed.entries.map(entry),
    "</feed>",
    "",
  ].join("\n");
}

/** The response that serves a feed. Readers poll, so a minute of caching spares the API. */
export function atomResponse(feed: AtomFeed): Response {
  return new Response(atomFeed(feed), {
    headers: {
      "content-type": "application/atom+xml; charset=utf-8",
      "cache-control": "public, max-age=60",
    },
  });
}
