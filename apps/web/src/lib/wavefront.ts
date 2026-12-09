/** A ring spreading from an epicentre, in canvas pixels and seconds. */
export interface Ripple {
  x: number;
  y: number;
  born: number;
}

export const RIPPLE_SPEED = 280;
export const RIPPLE_LIFE = 3.2;
const BAND = 26;

/**
 * How lit a cell at (x, y) is at time `now`, 0 to 1: the brightest ring that
 * passes the cell, sharp at its front and dimming as it ages.
 */
export function cellLight(x: number, y: number, ripples: readonly Ripple[], now: number): number {
  let light = 0;
  for (const ripple of ripples) {
    const age = now - ripple.born;
    if (age < 0 || age > RIPPLE_LIFE) continue;
    const behind = age * RIPPLE_SPEED - Math.hypot(x - ripple.x, y - ripple.y);
    // Ahead of the front the sea is still; behind it the ring trails off.
    if (behind < -BAND / 3) continue;
    const front = Math.exp(-((behind / BAND) ** 2));
    light = Math.max(light, front * (1 - age / RIPPLE_LIFE));
  }
  return light;
}

/** Drops the ripples whose ring has faded out. */
export function liveRipples(ripples: readonly Ripple[], now: number): Ripple[] {
  return ripples.filter((ripple) => now - ripple.born <= RIPPLE_LIFE);
}
