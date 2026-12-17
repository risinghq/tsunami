import { afterAll, beforeAll, describe, expect, it, vi } from "vitest";

import { openTestDatabase } from "../../../test/d1.ts";

const mocks = vi.hoisted(() => ({ env: {} as Record<string, unknown> }));
vi.mock("cloudflare:workers", () => ({ env: mocks.env }));

import { GET } from "../../routes/(data)/events/feed.xml/+server";
import { putForecast } from "./forecasts.js";
import { putQuake } from "./quakes.js";

const MAPPED = {
  number: 412,
  origin: "2026-12-01T03:04:05+00:00",
  lon: -77.1,
  lat: -12.05,
  depth: 48_000,
  magnitude: 5.24,
  stations: 12,
  records: 10,
  largest_intensity: 5.2,
  largest_pga: 0.123,
  files: ["pga.json"],
  error: null,
  mapped_at: "2026-12-01T03:20:00+00:00",
  documents: {},
};
const UNMAPPED = {
  ...MAPPED,
  number: 405,
  stations: 1,
  files: [],
  error: "no records",
  mapped_at: "2026-11-30T00:00:00Z",
};

const { env, close } = await openTestDatabase();
afterAll(close);
beforeAll(() => Object.assign(mocks.env, env));

function feed() {
  return GET({ url: new URL("https://tsdhn.example/events/feed.xml") } as never);
}

describe("quake feed", () => {
  it("lists each quake with an absolute link to its page", async () => {
    await Promise.all([putQuake(MAPPED), putQuake(UNMAPPED)]);

    const response = await feed();
    const xml = await response.text();

    expect(response.headers.get("content-type")).toBe("application/atom+xml; charset=utf-8");
    expect(xml).toContain(
      '<link rel="self" type="application/atom+xml" href="https://tsdhn.example/events/feed.xml"/>',
    );
    expect(xml).toContain("<id>https://tsdhn.example/events/412</id>");
    expect(xml).toContain("<title>Sismo M 5.2 · 12.1°S 77.1°O</title>");
    expect(xml).toContain(
      "<summary>48 km de profundidad · 12 estaciones · intensidad máxima V · PGA 12.3 cm/s². Fuente: Red Acelerográfica Nacional del IGP (ACELDAT)",
    );
    expect(xml).toContain(
      "<summary>48 km de profundidad · 1 estación · sin mapa de sacudimiento. Fuente:",
    );
    expect(xml).toContain("<rights>Fuente: Red Acelerográfica Nacional del IGP (ACELDAT)");
    expect(xml).toContain("<published>2026-12-01T03:04:05.000Z</published>");
    expect(xml).toContain("<updated>2026-12-01T03:20:00.000Z</updated>\n  <rights>");
  });

  it("says why a forecast ran", async () => {
    await putForecast({
      event: "igp413",
      origin: "2026-12-02T05:00:00+00:00",
      lon: -77.5,
      lat: -12.3,
      depth: 31.6,
      magnitude: 6.84,
      magnitude_type: "",
      place: "",
      fault: "table",
      simulation_id: "00000000-0000-5000-8000-000000000413",
      status: "running",
      files: [],
      trigger: { source: "igp", magnitude: 6.84, depth: 31.6, sea: 12.4 },
      updated_at: "2026-12-02T05:02:00+00:00",
    });

    const xml = await (await feed()).text();

    expect(xml).toContain(
      "<summary>32 km de profundidad · pronóstico de tsunami en curso: el IGP registró un sismo M 6.8 a 32 km de profundidad y a 12 km del mar.</summary>",
    );
  });

  it("keeps the newest fifty", async () => {
    const latest = Date.parse("2026-12-10T00:00:00Z");
    const origin = (index: number) => new Date(latest - index * 60_000).toISOString();
    await Promise.all(
      Array.from({ length: 60 }, (_, index) =>
        putQuake({ ...MAPPED, number: index, origin: origin(index) }),
      ),
    );

    const xml = await (await feed()).text();

    expect(xml.match(/<entry>/gu)).toHaveLength(50);
    expect(xml).toContain("/events/49</id>");
    expect(xml).not.toContain("/events/50</id>");
  });
});
