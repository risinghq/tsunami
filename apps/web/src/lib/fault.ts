/** Okada's μ/(λ+μ) for a Poisson's ratio of 0.25, as the forecast model takes it. */
const MU_RATIO = 0.5;
const RIGIDITY_PA = 4e10;
/** The forecast model lowers a fault until its upper edge is this deep. */
const MIN_TOP_KM = 1;

export interface Fault {
  /** In km. */
  length: number;
  /** In km, along the dip. */
  width: number;
  /** In metres. */
  slip: number;
  /** Of the fault's centre, in km. */
  depth: number;
  /** In degrees. */
  dip: number;
}

const radians = (degrees: number) => (degrees * Math.PI) / 180;

/** The reverse fault the forecast model gives a magnitude, after Papazachos et al. (2004). */
export function faultOf(magnitude: number, depth: number, dip: number): Fault {
  const length = 10 ** (0.55 * magnitude - 2.19);
  const width = 10 ** (0.31 * magnitude - 0.63);
  const moment = 10 ** (1.5 * magnitude + 9.1);
  return {
    length,
    width,
    slip: moment / (RIGIDITY_PA * length * width * 1e6),
    depth: Math.max(depth, MIN_TOP_KM + (width / 2) * Math.sin(radians(dip))),
    dip,
  };
}

/**
 * Metres the sea floor rises over the middle of a reverse fault, `updip` km from its centre
 * toward its upper edge: the vertical dip-slip displacement of Okada (1985), equation 26.
 */
export function upliftAt({ length, width, slip, depth, dip }: Fault, updip: number): number {
  const sin = Math.sin(radians(dip));
  const cos = Math.cos(radians(dip));
  const bottom = depth + (width / 2) * sin;
  const y = updip + (width / 2) * cos;
  const p = y * cos + bottom * sin;
  const q = y * sin - bottom * cos;

  const corner = (xi: number, eta: number) => {
    const r = Math.hypot(xi, eta, q);
    const x = Math.hypot(xi, q);
    const down = eta * sin - q * cos;
    const i5 =
      ((MU_RATIO * 2) / cos) *
      Math.atan((eta * (x + q * cos) + x * (r + x) * sin) / (xi * (r + x) * cos));
    const angle = q === 0 ? 0 : Math.atan((xi * eta) / (q * r));
    return (down * q) / (r * (r + xi)) + sin * angle - i5 * sin * cos;
  };

  const half = length / 2;
  const sum =
    corner(half, p) - corner(half, p - width) - corner(-half, p) + corner(-half, p - width);
  return (-slip / (2 * Math.PI)) * sum;
}
