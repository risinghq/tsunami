/**
 * Writes the landing page's replay, `src/lib/data/pisco-2007.*`, from the folder of a finished
 * forecast run:
 *
 *   uv run tsdhn run --mw 8.0 --depth 39 --lat -13.39 --lon -76.60 \
 *     --origin 2007-08-15T23:40:57 --work-dir RUN
 *   bun run data:replay RUN
 */
import { join } from "node:path";
import { gzipSync } from "node:zlib";

import type { Replay } from "../src/lib/replay.ts";
import { parseStationRecords } from "../src/lib/station-records.ts";
import { type Frames, parseFrames, parseFramesHeader } from "../src/lib/surface-frames.ts";

/** Cells of the run averaged into one of the page's, along each side. */
const BLOCK = 4;

const folder = join(process.argv[2], "forecast");
const read = (name: string) => Bun.file(join(folder, name));

const header = parseFramesHeader(await read("frames.json").json());
if (!header) throw new Error("The run kept no frames");
const run = parseFrames(header, await read("frames.i8").arrayBuffer());
const { time, stations } = parseStationRecords(await read("stations.json").json());

/** The run with each block of cells as one: the mean of its sea, or land where most of it is. */
function shrink({ header: from, values }: Frames): Frames {
  const width = Math.floor(from.width / BLOCK);
  const height = Math.floor(from.height / BLOCK);
  const dx = (from.east - from.west) / (from.width - 1);
  const dy = (from.north - from.south) / (from.height - 1);
  const west = from.west + (dx * (BLOCK - 1)) / 2;
  const north = from.north - (dy * (BLOCK - 1)) / 2;
  const small = new Int8Array(from.count * width * height);
  for (let cell = 0; cell < small.length; cell++) {
    const frame = Math.floor(cell / (width * height));
    const row = Math.floor(cell / width) % height;
    let sum = 0;
    let sea = 0;
    for (let part = 0; part < BLOCK ** 2; part++) {
      const y = row * BLOCK + Math.floor(part / BLOCK);
      const x = (cell % width) * BLOCK + (part % BLOCK);
      const raw = values[(frame * from.height + y) * from.width + x];
      if (raw === from.nodata) continue;
      sum += Math.sign(raw) * (raw / 127) ** 2;
      sea++;
    }
    const mean = sum / sea;
    small[cell] =
      sea * 2 < BLOCK ** 2
        ? from.nodata
        : Math.round(Math.sign(mean) * Math.sqrt(Math.abs(mean)) * 127);
  }
  return {
    header: {
      ...from,
      west,
      north,
      east: west + dx * BLOCK * (width - 1),
      south: north - dy * BLOCK * (height - 1),
      width,
      height,
    },
    values: small,
  };
}

const sea = shrink(run);
const last = sea.header.time.at(-1) ?? 0;
const samples = time.filter((second) => second <= last).length;
const replay: Replay = {
  sea: sea.header,
  time: time.slice(0, samples),
  ports: stations.map(({ name, lat, lon, arrival, series }) => ({
    name,
    lat,
    lon,
    arrival,
    series: series.slice(0, samples),
  })),
};

const data = new URL("../src/lib/data/", import.meta.url);
await Bun.write(new URL("pisco-2007.json", data), `${JSON.stringify(replay)}\n`);
await Bun.write(new URL("pisco-2007.frames", data), gzipSync(sea.values, { level: 9 }));
