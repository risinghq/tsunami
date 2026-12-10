import { z } from "zod";
import { type Bounds, type Ramp, cellAt, colorAt } from "#lib/forecast-grid.js";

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
  return parsed.count >= 1 &&
    parsed.time.length === parsed.count &&
    parsed.width >= 2 &&
    parsed.height >= 2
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
export function frameValueAt(
  { header, values }: Frames,
  frame: number,
  lon: number,
  lat: number,
): number | null {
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

const SURFACE_LUT = Array.from({ length: 256 }, (_, i) => colorAt(SURFACE_RAMP, i / 255));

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
  const start = frame * width * height;
  out.fill(0);
  for (let row = 0; row < height; row++) {
    const from = start + rows[row] * width;
    for (let col = 0; col < width; col++) {
      const raw = values[from + col];
      if (raw === header.nodata || raw === 0) continue;
      const [r, g, b] = SURFACE_LUT[Math.round(((raw + 127) / 254) * 255)];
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
