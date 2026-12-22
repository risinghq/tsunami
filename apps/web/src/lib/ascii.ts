/** Maps a cell (x and y in 0..1, top-left origin) to an ink density in 0..1. */
export type AsciiShape = (x: number, y: number) => number;

const ramp = " .:-=+xX";

/** A stable pseudo-random value in 0..1 per cell. Integer arithmetic only, so the server and the browser print the same text. */
export function grain(column: number, row: number): number {
  let hash = Math.imul(column + 1, 0x27d4eb2d) ^ Math.imul(row + 1, 0x165667b1);
  hash = Math.imul(hash ^ (hash >>> 15), 0x85ebca6b);
  hash ^= hash >>> 13;
  return (hash >>> 0) / 0xffffffff;
}

/** A cell shows a glyph with probability equal to its density: thin regions read as specks, dense ones as texture. */
export function renderAscii(shape: AsciiShape, columns: number, rows: number): string {
  const lines: string[] = [];
  for (let row = 0; row < rows; row += 1) {
    let line = "";
    for (let column = 0; column < columns; column += 1) {
      const density = Math.min(1, shape(column / (columns - 1), row / (rows - 1)));
      if (density <= 0 || grain(column, row) >= density) {
        line += " ";
        continue;
      }
      const weight = density * (0.55 + 0.45 * grain(row, column));
      line += ramp[Math.max(1, Math.round(weight * (ramp.length - 1)))];
    }
    lines.push(line.trimEnd());
  }
  return lines.join("\n");
}

/** A rounded bump of height 1 centred on `center` with half-width `width`. */
function bump(x: number, center: number, width: number): number {
  const offset = (x - center) / width;
  return 1 / (1 + offset * offset);
}

/**
 * Open water with a low swell on the left and a crest that travels right,
 * growing as it nears the coast. At `travel` 1 the crest stands tall near the
 * right edge with a breaker ahead of it.
 */
export function waveAt(travel: number): AsciiShape {
  const center = 0.3 + 0.4 * travel;
  const height = 0.3 + 0.32 * travel;
  const breaker = 0.2 * travel;
  return (x, y) => {
    const crest =
      0.78 -
      0.14 * bump(x, 0.22, 0.1) -
      height * bump(x, center, 0.11) -
      breaker * bump(x, 0.9, 0.05);
    if (y < crest) return 0;
    return 0.12 + (0.88 * (y - crest)) / (1 - crest);
  };
}

export const waveShape: AsciiShape = waveAt(1);

/** Seconds for one crest to cross the field; `swellAt` repeats with this period. */
export const SWELL_PERIOD = 4.5;

/** How far apart the crests run, as a fraction of a crossing. */
const CREST_OFFSETS = [0, 0.5];

/**
 * Open water at `seconds`: three ripple trains drift right while two crests
 * cross half a period apart. Each crest rises as it nears the coast on the
 * right, throws spray ahead of itself and collapses there. Every term repeats
 * each SWELL_PERIOD, so frames loop without a seam.
 */
export function swellAt(seconds: number): AsciiShape {
  const travel = (((seconds % SWELL_PERIOD) + SWELL_PERIOD) % SWELL_PERIOD) / SWELL_PERIOD;
  const phase = 2 * Math.PI * travel;
  const crests = CREST_OFFSETS.map((offset) => {
    const at = (travel + offset) % 1;
    return {
      center: -0.15 + 1.2 * at,
      // Rises over the first 80% of the crossing, then breaks.
      surge: at < 0.8 ? at / 0.8 : (1 - at) / 0.2,
      // Spray swells and dies over the last 40%, so it is gone when the crest restarts.
      spray: at > 0.6 ? Math.sin((Math.PI * (at - 0.6)) / 0.4) : 0,
    };
  });
  return (x, y) => {
    const ripple =
      0.05 * Math.sin(2 * Math.PI * 4 * x - 4 * phase) +
      0.03 * Math.sin(2 * Math.PI * 9 * x - 9 * phase + 1) +
      0.015 * Math.sin(2 * Math.PI * 17 * x - 13 * phase + 2);
    let lift = 0;
    let spray = 0;
    for (const crest of crests) {
      lift += 0.55 * crest.surge * (0.4 + 0.6 * x) * bump(x, crest.center, 0.07);
      spray = Math.max(spray, crest.spray * bump(x, crest.center + 0.05, 0.04));
    }
    const surface = 0.62 - ripple - lift;
    if (y >= surface) return 0.15 + (0.85 * (y - surface)) / (1 - surface);
    const above = surface - y;
    return above < 0.25 ? 0.5 * spray * (1 - above / 0.25) : 0;
  };
}
