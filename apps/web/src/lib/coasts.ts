import catalogue from "../../../../packages/tsdhn/tsdhn/data/coasts.json";

interface Box {
  west: number;
  east: number;
  south: number;
  north: number;
}

/** A stretch of coast prepared for flooding. The first of its elevation models is the default. */
export interface Coast {
  id: string;
  name: string;
  box: Box;
  terrains: readonly string[];
}

/** Every coast a run can flood, north to south; the model package owns the list. */
export const COASTS: readonly Coast[] = catalogue;

interface Terrain {
  name: string;
  summary: string;
}

/** What the form says of each elevation model a coast may offer. */
const TERRAINS: Readonly<Record<string, Terrain>> = {
  deltadtm: {
    name: "DeltaDTM",
    summary: "Terreno sin edificios ni árboles. Es el recomendado.",
  },
  gem15: {
    name: "GEM-15",
    summary: "Terreno sin edificios ni árboles, de Google. Es experimental.",
  },
  glo30: {
    name: "Copernicus GLO-30",
    summary: "Incluye los techos y las copas de los árboles, que frenan el agua.",
  },
};

export function coastById(id: string | null): Coast | undefined {
  return COASTS.find((coast) => coast.id === id);
}

export function terrainText(id: string): Terrain {
  return TERRAINS[id] ?? { name: id, summary: "" };
}

/** The open-ocean grid a flood starts from, as packages/tsunami/tsunami/scenario sizes it. */
const OCEAN = { margin: 5, latitude: 80, cellsPerDegree: 60, maxCells: 2_500_000 } as const;

/** Whether one grid can hold both the epicentre and the coast. */
export function isWithinReach(coast: Coast, source: { lat: number; lon: number }): boolean {
  const lat = (coast.box.south + coast.box.north) / 2;
  const lon = (coast.box.west + coast.box.east) / 2;
  // The shorter way round, so a source across the antimeridian is as near as it is on the globe.
  const apart = Math.abs(lon - source.lon) % 360;
  const width = Math.min(apart, 360 - apart) + 2 * OCEAN.margin;
  const south = Math.max(Math.min(lat, source.lat) - OCEAN.margin, -OCEAN.latitude);
  const north = Math.min(Math.max(lat, source.lat) + OCEAN.margin, OCEAN.latitude);
  return width * (north - south) * OCEAN.cellsPerDegree ** 2 <= OCEAN.maxCells;
}
