/**
 * Writes `src/lib/data/land.json`, the coarse land mask of the landing page's sea, from the
 * public domain Natural Earth 1:50m land outline:
 *
 *   bun scripts/land.ts ne_50m_land.geojson
 */
import { z } from "zod";
import type { LandMask } from "../src/lib/pacific.ts";

const ring = z.array(z.tuple([z.number(), z.number()]));
const outlineSchema = z.object({
  features: z.array(
    z.object({
      geometry: z.discriminatedUnion("type", [
        z.object({ type: z.literal("Polygon"), coordinates: z.array(ring) }),
        z.object({ type: z.literal("MultiPolygon"), coordinates: z.array(z.array(ring)) }),
      ]),
    }),
  ),
});

const STEP = 0.5;
const WEST = -180;
const EAST = -20;
const NORTH = 34;
const SOUTH = -62;

const outline = outlineSchema.parse(await Bun.file(process.argv[2]).json());
const rings = outline.features.flatMap(({ geometry }) =>
  geometry.type === "Polygon" ? geometry.coordinates : geometry.coordinates.flat(),
);

/** The longitudes where a parallel crosses a coast, west to east: land lies between each pair. */
function crossings(lat: number): number[] {
  return rings
    .flatMap((points) =>
      points.slice(1).flatMap(([lon, y], index) => {
        const [lastLon, lastY] = points[index];
        if (y > lat === lastY > lat) return [];
        return [lastLon + ((lat - lastY) / (y - lastY)) * (lon - lastLon)];
      }),
    )
    .toSorted((a, b) => a - b);
}

const columns = (EAST - WEST) / STEP;
const rows = Array.from({ length: (NORTH - SOUTH) / STEP }, (_, row) => {
  const coasts = crossings(NORTH - (row + 0.5) * STEP);
  const runs = [0];
  let land = false;
  for (let column = 0; column < columns; column += 1) {
    const lon = WEST + (column + 0.5) * STEP;
    const here = coasts.filter((coast) => coast < lon).length % 2 === 1;
    if (here !== land) runs.push(0);
    land = here;
    runs[runs.length - 1] += 1;
  }
  return runs;
});

const mask: LandMask = { west: WEST, north: NORTH, step: STEP, rows };
await Bun.write(new URL("../src/lib/data/land.json", import.meta.url), `${JSON.stringify(mask)}\n`);
