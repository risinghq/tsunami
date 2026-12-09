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
export const SWELL_PERIOD = 12;

/**
 * Open water at `seconds`: two ripple trains drift right while one crest
 * crosses from the left edge, rising as it nears the coast on the right and
 * collapsing there. Every term repeats each SWELL_PERIOD, so frames loop
 * without a seam.
 */
export function swellAt(seconds: number): AsciiShape {
  const travel = (((seconds % SWELL_PERIOD) + SWELL_PERIOD) % SWELL_PERIOD) / SWELL_PERIOD;
  const phase = 2 * Math.PI * travel;
  // Rises over the first 85% of the crossing, then breaks.
  const surge = travel < 0.85 ? travel / 0.85 : (1 - travel) / 0.15;
  const center = -0.1 + 1.05 * travel;
  return (x, y) => {
    const ripple =
      0.03 * Math.sin(2 * Math.PI * 5 * x - 3 * phase) +
      0.018 * Math.sin(2 * Math.PI * 11 * x - 7 * phase + 1);
    const crest = 0.72 - ripple - 0.42 * surge * (0.45 + 0.55 * x) * bump(x, center, 0.09);
    if (y < crest) return 0;
    return 0.12 + (0.88 * (y - crest)) / (1 - crest);
  };
}
