import { z } from "zod";

/**
 * A grid as `tsunami.gridfile` writes it: little-endian u16 values in rows
 * from north to south, beside a JSON header. `value × scale` is in `unit`.
 * The forecast writes heights in metres and arrival times in seconds, where
 * `nodata` marks land and cells the wave never reached. A quake map writes
 * shaking in m/s², its ln sigma, and intensity in MMI.
 */
export const GRID_UNITS = ["m", "s", "MMI", "m/s²", "ln"] as const;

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

/**
 * Snapshots of the sea surface as `tsunami.gridfile.write_frames` writes them: one signed byte a
 * cell, frame after frame, each in rows from north to south. A byte b is
 * `sign(b) × scale × (b / 127)²` metres, so most bytes go to the small waves far from the source.
 */
export interface FramesHeader extends Bounds {
  count: number;
  /** Seconds after the quake, one per frame. */
  time: number[];
  scale: number;
  nodata: number;
}

export interface Frames {
  header: FramesHeader;
  values: Int8Array;
}

const framesHeaderSchema = z.object({
  west: z.number(),
  east: z.number(),
  south: z.number(),
  north: z.number(),
  width: z.number(),
  height: z.number(),
  count: z.number(),
  time: z.array(z.number()),
  scale: z.number(),
  nodata: z.number(),
}) satisfies z.ZodType<FramesHeader>;

/** A frames header from a job's documents, or null when the run kept no frames. */
export function parseFramesHeader(header: unknown): FramesHeader | null {
  const result = framesHeaderSchema.safeParse(header);
  if (!result.success) return null;
  const parsed = result.data;
  return parsed.count >= 1 && parsed.time.length === parsed.count && parsed.width >= 2 && parsed.height >= 2
    ? parsed
    : null;
}

export function parseFrames(header: FramesHeader, bytes: ArrayBuffer): Frames {
  if (bytes.byteLength !== header.count * header.width * header.height) {
    throw new Error("The frames do not match their header");
  }
  return { header, values: new Int8Array(bytes) };
}

/** The sea surface in metres at the cell nearest a point in one frame, or null off the sea. */
export function frameValueAt({ header, values }: Frames, frame: number, lon: number, lat: number): number | null {
  const cell = cellAt(header, lon, lat);
  if (cell === null) return null;
  const raw = values[frame * header.width * header.height + cell];
  if (raw === header.nodata) return null;
  return Math.sign(raw) * header.scale * (raw / 127) ** 2;
}

// ColorBrewer RdBu, reversed: troughs blue, crests red. The middle is never drawn, since the calm
// sea is left clear.
export const SURFACE_RAMP: Ramp = {
  stops: [
    [33, 102, 172],
    [103, 169, 207],
    [209, 229, 240],
    [253, 219, 199],
    [239, 138, 98],
    [178, 24, 43],
  ],
};

/**
 * RGBA pixels for one frame, placed for Web Mercator like `paintGrid`. A byte maps straight onto
 * the ramp, since the file already spreads its bytes by the square root. Cells fade in from clear
 * as the sea leaves rest, so the calm sea and land show the basemap.
 */
export function paintFrame(
  { header, values }: Frames,
  frame: number,
  rows: Uint32Array,
  out: Uint8ClampedArray<ArrayBuffer>,
): Uint8ClampedArray<ArrayBuffer> {
  const { width, height } = header;
  const lut = Array.from({ length: 256 }, (_, i) => colorAt(SURFACE_RAMP, i / 255));
  const start = frame * width * height;
  out.fill(0);
  for (let row = 0; row < height; row++) {
    const from = start + rows[row] * width;
    for (let col = 0; col < width; col++) {
      const raw = values[from + col];
      if (raw === header.nodata || raw === 0) continue;
      const [r, g, b] = lut[Math.round(((raw + 127) / 254) * 255)];
      const p = (row * width + col) * 4;
      out[p] = r;
      out[p + 1] = g;
      out[p + 2] = b;
      // Full colour from about 6% of the frames' largest wave; the square root puts that at 32.
      out[p + 3] = Math.min(230, Math.abs(raw) * 8);
    }
  }
  return out;
}

function steps({ west, east, south, north, width, height }: Bounds) {
  return { dx: (east - west) / (width - 1), dy: (north - south) / (height - 1) };
}

/**
 * The grid's outer edges as an image's corners, clockwise from the north-west.
 * Longitudes are moved to start in -180..180 and grow eastward from there, so
 * a grid across the antimeridian runs past 180, which MapLibre accepts.
 */
export function gridCorners(header: Bounds): [Point, Point, Point, Point] {
  const { dx, dy } = steps(header);
  const west = wrap(header.west - dx / 2);
  const east = west + (header.east - header.west) + dx;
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
function cellAt(bounds: Bounds, lon: number, lat: number): number | null {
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
