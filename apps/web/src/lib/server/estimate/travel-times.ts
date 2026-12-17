import type { TravelTimes } from "#lib/schema/compute.js";
import type { EarthquakeInput } from "#lib/schema/earthquake.js";

import type { ModelData, Place } from "./model-data.js";

const EARTH_RADIUS_KM = 6370.8;
const GRAVITY_M_PER_S2 = 9.80665;
const PATH_KM_PER_DEGREE = 110;
/** Simpson's rule needs an even number of intervals. */
const INTERVALS = 100;

const HOUR_MS = 3_600_000;

const radians = (degrees: number) => (degrees * Math.PI) / 180;

/** The angle between two places at the Earth's centre, in radians. */
function angleBetween(from: Place, to: Place): number {
  const cosine =
    Math.cos(radians(from.lat)) * Math.cos(radians(to.lat)) * Math.cos(radians(from.lon - to.lon)) +
    Math.sin(radians(from.lat)) * Math.sin(radians(to.lat));
  return Math.acos(Math.min(Math.max(cosine, -1), 1));
}

/** Hours a long wave takes over the sea floor on the way, by Simpson's rule. */
function hoursOverSeaFloor(
  from: Place,
  to: Place,
  angle: number,
  heightAt: ModelData["heightAt"],
): number {
  const distance = EARTH_RADIUS_KM * angle;
  const stride = ((angle * 180) / Math.PI / INTERVALS / distance) * PATH_KM_PER_DEGREE;
  let sum = 0;
  for (let index = 0; index <= INTERVALS; index += 1) {
    const lon = from.lon + index * stride * (to.lon - from.lon);
    const lat = from.lat + index * stride * (to.lat - from.lat);
    const kmPerHour = Math.sqrt(GRAVITY_M_PER_S2 * Math.abs(heightAt(lon, lat))) * 3.6;
    const inner = index % 2 === 1 ? 4 : 2;
    sum += (index === 0 || index === INTERVALS ? 1 : inner) / kmPerHour;
  }
  return 0.5 * (distance / INTERVALS / 3) * sum;
}

/** The empirical rules of the arrival times; docs/science.md lists them. */
function hoursBetween(
  from: Place,
  to: Place,
  angle: number,
  heightAt: ModelData["heightAt"],
): number {
  const distance = EARTH_RADIUS_KM * angle;
  if (distance >= 750) return distance / 790 + 0.2;
  if (from.lat < -19 || from.lat > 0) return distance / 700;
  const hours = hoursOverSeaFloor(from, to, angle, heightAt);
  if (hours > 3) return distance / 733 + 0.25;
  if (hours > 1.4 && hours < 3) return distance / 690 + 0.2;
  return hours;
}

/** The first wave's arrival at each port and point, to the second, and its distance in km. */
export function travelTimesOf(
  input: Pick<EarthquakeInput, "lon0" | "lat0" | "origin" | "points">,
  model: ModelData,
): TravelTimes {
  const epicenter = { name: "epicenter", lon: input.lon0, lat: input.lat0 };
  const origin = Date.parse(input.origin);
  const ports = [...model.ports, ...(input.points ?? [])].flatMap((port) => {
    const angle = angleBetween(epicenter, port);
    const hours = hoursBetween(epicenter, port, angle, model.heightAt);
    // A source exactly at a port has no path to time.
    if (Number.isNaN(hours)) return [];
    const arrival = new Date(origin + hours * HOUR_MS).toISOString();
    return [{ name: port.name, distance: EARTH_RADIUS_KM * angle, arrival }];
  });
  return {
    arrival_times: Object.fromEntries(
      ports.map(({ name, arrival }) => [name, `${arrival.slice(0, 19)}Z`]),
    ),
    distances: Object.fromEntries(ports.map(({ name, distance }) => [name, distance])),
  };
}
