import { describe, expect, it } from "vitest";

import { atomFeed, type AtomEntry } from "./atom.js";

const FEED = {
  title: "Sismos",
  subtitle: "Eventos",
  self: "https://tsdhn.example/quakes/feed.xml",
  alternate: "https://tsdhn.example/quakes",
  rights: "Fuente: IGP",
};

function item(id: string, updated: string): AtomEntry {
  return { id, title: id, link: id, published: updated, updated, summary: "" };
}

describe("atom feed", () => {
  it("escapes text and attributes so a quake's text cannot break the document", () => {
    const xml = atomFeed({
      ...FEED,
      entries: [
        {
          ...item("https://tsdhn.example/q?a=1&b=2", "2026-12-01T00:00:00Z"),
          summary: `<b>"x" & 'y'</b>`,
        },
      ],
    });

    expect(xml).toContain('href="https://tsdhn.example/q?a=1&amp;b=2"');
    expect(xml).toContain(
      "<summary>&lt;b&gt;&quot;x&quot; &amp; &apos;y&apos;&lt;/b&gt;</summary>",
    );
    expect(xml).not.toContain("<b>");
  });

  it("stamps the feed with its newest entry, in UTC", () => {
    const xml = atomFeed({
      ...FEED,
      entries: [item("a", "2026-12-01T05:00:00-05:00"), item("b", "2026-12-01T09:00:00Z")],
    });

    expect(xml).toContain("<updated>2026-12-01T10:00:00.000Z</updated>\n  <rights>");
  });

  it("stamps an empty feed with the time it was built", () => {
    const xml = atomFeed({ ...FEED, entries: [] }, new Date("2026-12-07T12:00:00Z"));

    expect(xml).toContain("<updated>2026-12-07T12:00:00.000Z</updated>");
    expect(xml).not.toContain("<entry>");
  });
});
