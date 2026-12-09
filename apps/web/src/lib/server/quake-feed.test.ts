import { isHttpError } from "@sveltejs/kit";
import { beforeEach, describe, expect, it, vi } from "vitest";

const mocks = vi.hoisted(() => ({ GET: vi.fn() }));

vi.mock("#lib/server/compute-api.js", () => ({ computeClient: () => ({ GET: mocks.GET }) }));
import { GET } from "../../routes/(site)/quakes/feed.xml/+server";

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
};
const UNMAPPED = {
  ...MAPPED,
  number: 405,
  stations: 1,
  files: [],
  error: "no records",
  mapped_at: "2026-11-30T00:00:00Z",
};

function answer(status: number, data?: unknown) {
  return { data, response: new Response(null, { status }) };
}

function get(): Promise<Response> {
  return Promise.resolve(
    GET({ fetch, url: new URL("https://tsdhn.example/quakes/feed.xml") } as never),
  );
}

beforeEach(() => vi.resetAllMocks());

describe("quake feed", () => {
  it("lists each quake with an absolute link to its page", async () => {
    mocks.GET.mockResolvedValue(answer(200, { quakes: [MAPPED, UNMAPPED] }));

    const response = await get();
    const xml = await response.text();

    expect(response.headers.get("content-type")).toBe("application/atom+xml; charset=utf-8");
    expect(mocks.GET).toHaveBeenCalledWith("/api/v1/quakes");
    expect(xml).toContain(
      '<link rel="self" type="application/atom+xml" href="https://tsdhn.example/quakes/feed.xml"/>',
    );
    expect(xml).toContain("<id>https://tsdhn.example/quakes/412</id>");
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

  it("keeps the newest fifty", async () => {
    const quakes = Array.from({ length: 60 }, (_, index) => ({ ...MAPPED, number: index }));
    mocks.GET.mockResolvedValue(answer(200, { quakes }));

    const xml = await (await get()).text();

    expect(xml.match(/<entry>/gu)).toHaveLength(50);
    expect(xml).toContain("/quakes/49</id>");
    expect(xml).not.toContain("/quakes/50</id>");
  });

  it("passes storage down on as unavailable", async () => {
    mocks.GET.mockResolvedValue(answer(503));

    const caught: unknown = await get().catch((error: unknown) => error);

    expect(isHttpError(caught) && caught.status).toBe(503);
  });
});
