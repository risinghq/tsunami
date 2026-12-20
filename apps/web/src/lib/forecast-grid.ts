import { z } from "zod";

/**
 * A grid as `tsunami.gridfile` writes it: little-endian u16 values in rows
 * from north to south, beside a JSON header. `value × scale` is in `unit`.
 * The forecast writes heights in metres and arrival times in seconds, where
 * `nodata` marks land and cells the wave never reached. A flood writes depths
 * over land in metres, where `nodata` marks the sea and the land that stayed
 * dry. A quake map writes shaking in m/s², its ln sigma, and intensity in MMI.
 */
const GRID_UNITS = ["m", "s", "MMI", "m/s²", "ln"] as const;

export interface GridHeader {
  /** Bounds of the cell centres, in degrees. West may be on 0..360. */
  west: number;
  east: number;
  south: number;
  north: number;
  width: number;
  height: number;
  scale: number;
  nodata: number;
  unit: (typeof GRID_UNITS)[number];
}

export interface Grid {
  header: GridHeader;
  values: Uint16Array;
}

type Point = [lon: number, lat: number];

export interface Corner {
  lat: number;
  lon: number;
}

/** A painted grid and the lon, lat of its NW, NE, SE and SW image corners. */
export interface GridImage {
  image: ImageData;
  corners: [Point, Point, Point, Point];
}

const gridHeaderSchema = z.object({
  west: z.number(),
  east: z.number(),
  south: z.number(),
  north: z.number(),
  width: z.number(),
  height: z.number(),
  scale: z.number(),
  nodata: z.number(),
  unit: z.enum(GRID_UNITS),
}) satisfies z.ZodType<GridHeader>;

/** A grid header from a job's documents, or null when it is missing or malformed. */
export function parseGridHeader(header: unknown): GridHeader | null {
  const result = gridHeaderSchema.safeParse(header);
  return result.success ? result.data : null;
}

export function parseGrid(header: unknown, bytes: ArrayBuffer): Grid {
  const parsed = parseGridHeader(header);
  if (!parsed) throw new Error("The grid header is incomplete");
  if (
    parsed.width < 2 ||
    parsed.height < 2 ||
    bytes.byteLength !== parsed.width * parsed.height * 2
  ) {
    throw new Error("The grid does not match its header");
  }
  // Every browser is little-endian, as the file is.
  return { header: parsed, values: new Uint16Array(bytes) };
}

/** Where a grid or a set of frames lies: the bounds of its cell centres and its shape. */
export type Bounds = Pick<GridHeader, "west" | "east" | "south" | "north" | "width" | "height">;

function steps({ west, east, south, north, width, height }: Bounds) {
  return { dx: (east - west) / (width - 1), dy: (north - south) / (height - 1) };
}

/**
 * The grid's outer edges as an image's corners, clockwise from the north-west.
 * The image's centre is moved into -180..180 and its edges may run past
 * either side: MapLibre draws an image source on the tile under its centre,
 * so a centre outside the world draws nothing. A Pacific grid from 128 to 292
 * becomes -232..-68.
 */
export function gridCorners(header: Bounds): [Point, Point, Point, Point] {
  const { dx, dy } = steps(header);
  const span = header.east - header.west + dx;
  const west = wrap(header.west - dx / 2 + span / 2) - span / 2;
  const east = west + span;
  const north = header.north + dy / 2;
  const south = header.south - dy / 2;
  return [
    [west, north],
    [east, north],
    [east, south],
    [west, south],
  ];
}

function wrap(lon: number): number {
  return ((((lon + 180) % 360) + 360) % 360) - 180;
}

/** The value of the cell nearest to a point, in the grid's unit, or null off the sea. */
export function valueAt({ header, values }: Grid, lon: number, lat: number): number | null {
  const cell = cellAt(header, lon, lat);
  if (cell === null) return null;
  const raw = values[cell];
  return raw === header.nodata ? null : raw * header.scale;
}

/** The index of the cell nearest a point, rows from north to south, or null outside the grid. */
export function cellAt(bounds: Bounds, lon: number, lat: number): number | null {
  const { dx, dy } = steps(bounds);
  // Distance east of the westmost centre, on any longitude convention.
  let east = (((lon - bounds.west) % 360) + 360) % 360;
  if (east > 360 - dx / 2) east -= 360;
  const col = Math.round(east / dx);
  const row = Math.round((bounds.north - lat) / dy);
  if (col < 0 || col >= bounds.width || row < 0 || row >= bounds.height) return null;
  return row * bounds.width + col;
}

/** The largest value on the grid, in the grid's unit; 0 for an empty grid. */
export function gridMax({ header, values }: Grid): number {
  let top = 0;
  for (const raw of values) if (raw !== header.nodata && raw > top) top = raw;
  return top * header.scale;
}

/** The value below which `fraction` of the sea cells lie. */
export function gridQuantile({ header, values }: Grid, fraction: number): number {
  const counts = new Uint32Array(header.nodata);
  let total = 0;
  for (const raw of values) {
    if (raw === header.nodata) continue;
    counts[raw]++;
    total++;
  }
  if (total === 0) return 0;
  const target = fraction * total;
  let seen = 0;
  for (let raw = 0; raw < counts.length; raw++) {
    seen += counts[raw];
    if (seen >= target) return raw * header.scale;
  }
  return gridMax({ header, values });
}

export type Rgb = [r: number, g: number, b: number];

/** Evenly spaced colour stops from the bottom of a scale to its top. */
export interface Ramp {
  stops: Rgb[];
}

// ColorBrewer RdYlBu, reversed: calm sea blue, the largest waves red.
export const HEIGHT_RAMP: Ramp = {
  stops: [
    [44, 123, 182],
    [171, 217, 233],
    [255, 255, 191],
    [253, 174, 97],
    [215, 25, 28],
  ],
};

// ColorBrewer YlGnBu without its palest stop, which a light basemap hides: deeper water is darker.
export const DEPTH_RAMP: Ramp = {
  stops: [
    [199, 233, 180],
    [127, 205, 187],
    [65, 182, 196],
    [34, 94, 168],
    [8, 29, 88],
  ],
};

// ColorBrewer RdPu, reversed: the first waves dark, the last pale.
export const ARRIVAL_RAMP: Ramp = {
  stops: [
    [73, 0, 106],
    [174, 1, 126],
    [247, 104, 161],
    [252, 197, 192],
    [255, 247, 243],
  ],
};

/** The colour a fraction 0..1 of the way up the ramp. */
export function colorAt({ stops }: Ramp, fraction: number): Rgb {
  const at = Math.min(1, Math.max(0, fraction)) * (stops.length - 1);
  const low = Math.min(Math.floor(at), stops.length - 2);
  const t = at - low;
  const [a, b] = [stops[low], stops[low + 1]];
  const mix = (i: 0 | 1 | 2) => Math.round(a[i] + (b[i] - a[i]) * t);
  return [mix(0), mix(1), mix(2)];
}

/** A CSS gradient of the ramp from left to right, for a legend. */
export function rampGradient(ramp: Ramp): string {
  const last = ramp.stops.length - 1;
  const stops = ramp.stops.map(([r, g, b], i) => `rgb(${r} ${g} ${b}) ${(i / last) * 100}%`);
  return `linear-gradient(to right, ${stops.join(", ")})`;
}

export interface PaintOptions {
  ramp: Ramp;
  /** The value at the top of the ramp, in the grid's unit. */
  top: number;
  /** Leave cells above `top` clear instead of giving them the top colour. */
  clearAbove?: boolean;
  /**
   * Values, in the grid's unit, over which cells fade in from clear to full
   * alpha. Without it the weakest cells paint the grid's whole rectangle.
   */
  fade?: [from: number, to: number];
  /** 0 to 255. */
  alpha?: number;
}

const mercatorY = (lat: number) => Math.log(Math.tan(Math.PI / 4 + (lat * Math.PI) / 360));
const mercatorLat = (y: number) => (Math.atan(Math.exp(y)) * 360) / Math.PI - 90;

/**
 * The source row each image row shows. MapLibre stretches an image linearly
 * between its corners in Web Mercator, but the grid's rows are equally spaced
 * in latitude. Drawn as is, a grid 25° tall lands about 15 km south of the
 * coast at its middle. Image row r instead shows the cell at the latitude
 * Mercator puts there.
 */
export function mercatorRows(header: Bounds): Uint32Array {
  const { dy } = steps(header);
  const top = mercatorY(header.north + dy / 2);
  const bottom = mercatorY(header.south - dy / 2);
  const rows = new Uint32Array(header.height);
  for (let r = 0; r < header.height; r++) {
    const lat = mercatorLat(top + ((bottom - top) * (r + 0.5)) / header.height);
    const source = Math.round((header.north - lat) / dy);
    rows[r] = Math.min(header.height - 1, Math.max(0, source));
  }
  return rows;
}

/**
 * RGBA pixels for the grid, north row first, with rows placed for Web
 * Mercator (see `mercatorRows`) to fit `gridCorners`. Land is clear.
 */
export function paintGrid(
  { header, values }: Grid,
  { ramp, top, clearAbove = false, fade, alpha = 210 }: PaintOptions,
): Uint8ClampedArray<ArrayBuffer> {
  const pixels = new Uint8ClampedArray(values.length * 4);
  const lut = Array.from({ length: 256 }, (_, i) => colorAt(ramp, i / 255));
  const rows = mercatorRows(header);
  // The top and fade in stored units, so the loop does not scale every cell.
  const rawTop = top / header.scale;
  const [fadeFrom, fadeTo] = fade ? fade.map((v) => v / header.scale) : [-Infinity, -Infinity];
  for (let i = 0; i < values.length; i++) {
    const row = Math.floor(i / header.width);
    const raw = values[rows[row] * header.width + (i - row * header.width)];
    if (raw === header.nodata || (clearAbove && raw > rawTop)) continue;
    const [r, g, b] = lut[rawTop > 0 ? Math.min(255, Math.round((raw / rawTop) * 255)) : 255];
    const p = i * 4;
    pixels[p] = r;
    pixels[p + 1] = g;
    pixels[p + 2] = b;
    pixels[p + 3] =
      raw >= fadeTo ? alpha : alpha * Math.max(0, (raw - fadeFrom) / (fadeTo - fadeFrom));
  }
  return pixels;
}
