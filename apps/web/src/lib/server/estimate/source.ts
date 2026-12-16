import type { Calculation } from "#lib/schema/compute.js";
import type { EarthquakeInput } from "#lib/schema/earthquake.js";

import type { Mechanism, ModelData } from "./model-data.js";

const RIGIDITY_N_PER_M2 = 4e10;
const FAULT_PLANE_KM_PER_DEGREE = 111;
const MEAN_EARTH_KM_PER_DEGREE = (6371 * Math.PI) / 180;
/** Sixty nautical miles of 1853 m, which the model's corner formulas use. */
const CORNER_M_PER_DEGREE = 60 * 1853;

/** A source this close to the coast, in km, may make a tsunami from land. */
const NEAR_COAST_KM = 50;
/** A source deeper than this, in km, makes no tsunami. */
const DEEPEST_TSUNAMI_KM = 60;

const radians = (degrees: number) => (degrees * Math.PI) / 180;
const degrees = (angle: number) => (angle * 180) / Math.PI;

/** Planar distance in degrees, with the longitude difference taken around the circle. */
function degreesApart(place: { lon: number; lat: number }, lon: number, lat: number): number {
  const difference = Math.abs(place.lon - lon) % 360;
  return Math.hypot(Math.min(difference, 360 - difference), place.lat - lat);
}

function nearestMechanism(mechanisms: Mechanism[], lon: number, lat: number): Mechanism {
  return mechanisms.reduce((nearest, next) =>
    degreesApart(next, lon, lat) < degreesApart(nearest, lon, lat) ? next : nearest,
  );
}

function distanceToCoast(coast: ModelData["coast"], lon: number, lat: number): number {
  const apart = coast.map(([x, y]) => Math.hypot(x - lon, y - lat));
  return Math.min(...apart) * MEAN_EARTH_KM_PER_DEGREE;
}

function tsunamiWarning({ Mw, h }: EarthquakeInput, height: number, toCoast: number): string {
  if (height > 0) {
    return toCoast < NEAR_COAST_KM
      ? "El epicentro está en tierra, pero podría generar un tsunami"
      : "El epicentro está en tierra. NO genera tsunami";
  }
  if (h > DEEPEST_TSUNAMI_KM || Mw < 7) return "El epicentro está en el mar y NO genera tsunami";
  if (Mw >= 8.8) return "Genera un tsunami grande y destructivo";
  if (Mw >= 8.3995) return "Genera un tsunami potencialmente destructivo";
  if (Mw >= 7.9) return "Genera un tsunami pequeño";
  return "Probable tsunami pequeño y local";
}

function epicenterLocation(height: number, toCoast: number): string {
  if (height <= 0) return "mar";
  return toCoast > NEAR_COAST_KM ? "tierra" : "tierra cerca de costa";
}

interface Plane {
  lon: number;
  lat: number;
  /** In metres. */
  length: number;
  /** In metres, along the dip. */
  width: number;
  strike: number;
  dip: number;
}

/** The fault plane seen from above: the model's own parameters, and its outline as a closed ring. */
function rectangle({ lon, lat, length, width, strike, dip }: Plane) {
  const across = width * Math.cos(radians(dip));
  const beta = degrees(Math.atan(across / length));
  const alfa = strike - 270;
  const diagonal = Math.hypot(length, across);
  const a1 = (0.5 * diagonal * Math.sin(radians(alfa + beta))) / 1000;
  const b1 = (0.5 * diagonal * Math.cos(radians(alfa + beta))) / 1000;
  const xo = lon + b1 / FAULT_PLANE_KM_PER_DEGREE;
  const yo = lat - a1 / FAULT_PLANE_KM_PER_DEGREE;

  const alongStrike = { size: length / CORNER_M_PER_DEGREE, angle: -radians(strike - 90) };
  const alongDip = { size: across / CORNER_M_PER_DEGREE, angle: -radians(strike) };
  const corner = (u: number, v: number) => ({
    lon:
      xo +
      u * alongStrike.size * Math.cos(alongStrike.angle) +
      v * alongDip.size * Math.cos(alongDip.angle),
    lat:
      yo +
      u * alongStrike.size * Math.sin(alongStrike.angle) +
      v * alongDip.size * Math.sin(alongDip.angle),
  });

  return {
    parameters: { L1: length, W1: across, beta, alfa, h1: diagonal, a1, b1, xo, yo },
    corners: [corner(0, 0), corner(1, 0), corner(1, 1), corner(0, 1), corner(0, 0)],
  };
}

/**
 * The size, orientation and warning of an earthquake's source. Length and width
 * follow Papazachos et al. (2004), slip the Hanks and Kanamori moment relation.
 */
export function sourceOf(input: EarthquakeInput, model: ModelData): Calculation {
  const { Mw, lon0: lon, lat0: lat } = input;
  const length = 10 ** (0.55 * Mw - 2.19);
  const width = 10 ** (0.31 * Mw - 0.63);
  const moment = 10 ** (1.5 * Mw + 9.1);
  const { strike, dip } = nearestMechanism(model.mechanisms, lon, lat);
  const { parameters, corners } = rectangle({
    lon,
    lat,
    length: length * 1000,
    width: width * 1000,
    strike,
    dip,
  });
  const height = model.heightAt(lon, lat);
  const toCoast = distanceToCoast(model.coast, lon, lat);
  return {
    length,
    width,
    dislocation: moment / (RIGIDITY_N_PER_M2 * (length * 1000) * (width * 1000)),
    seismic_moment: moment,
    tsunami_warning: tsunamiWarning(input, height, toCoast),
    distance_to_coast: toCoast,
    azimuth: strike,
    dip,
    epicenter_location: epicenterLocation(height, toCoast),
    rectangle_parameters: parameters,
    rectangle_corners: corners,
  };
}
