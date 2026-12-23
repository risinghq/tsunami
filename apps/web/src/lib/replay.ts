import { type Frames, type FramesHeader, parseFrames } from "#lib/surface-frames.js";

export interface ReplayPort {
  name: string;
  lat: number;
  lon: number;
  /** Seconds until the sea first moves 1 cm, or null where it never does. */
  arrival: number | null;
  /** Metres over the still sea at each of the replay's times. */
  series: number[];
}

/** A finished run cut down for the landing page; `scripts/replay.ts` writes it. */
export interface Replay {
  sea: FramesHeader;
  /** Seconds after the earthquake of each value in a port's series. */
  time: number[];
  /** The ports from north to south. */
  ports: ReplayPort[];
}

/** The gzipped snapshots of a replay's sea. */
export async function readFrames(header: FramesHeader, file: Blob): Promise<Frames> {
  const plain = file.stream().pipeThrough(new DecompressionStream("gzip"));
  return parseFrames(header, await new Response(plain).arrayBuffer());
}

/** The height that takes the full colour, in every snapshot, so the wave is seen to lose height. */
export const FULL_COLOUR_METRES = 0.3;

export const CREST = [232, 72, 72];
export const TROUGH = [42, 134, 236];

/** RGBA pixels of one snapshot, a pixel a cell from the north-west: the calm sea and land are clear. */
export function paintSea(
  { header, values }: Frames,
  frame: number,
): Uint8ClampedArray<ArrayBuffer> {
  const size = header.width * header.height;
  const pixels = new Uint8ClampedArray(size * 4);
  // The bytes hold the root of the height, which keeps a low wave visible.
  const top = 127 * Math.sqrt(FULL_COLOUR_METRES / header.scale);
  for (let cell = 0; cell < size; cell++) {
    const raw = values[frame * size + cell];
    if (raw === header.nodata || raw === 0) continue;
    pixels.set(raw > 0 ? CREST : TROUGH, cell * 4);
    pixels[cell * 4 + 3] = Math.min(1, Math.abs(raw) / top) * 255;
  }
  return pixels;
}

/** Where a place falls on the replay's sea, as shares of its width and height. */
export function shareOf(
  { west, east, north, south, width, height }: FramesHeader,
  { lat, lon }: { lat: number; lon: number },
): { x: number; y: number } {
  const dx = (east - west) / (width - 1);
  const dy = (north - south) / (height - 1);
  return { x: (lon - west + dx / 2) / (dx * width), y: (north + dy / 2 - lat) / (dy * height) };
}

/** The highest sea of a record and the second it came. */
export function highest(time: number[], series: number[]): { metres: number; second: number } {
  const metres = Math.max(...series);
  return { metres, second: time[series.indexOf(metres)] };
}
