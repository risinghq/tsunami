import type { components } from "@tsdhn/api-client";

type TravelTimes = components["schemas"]["TsunamiTravelResponse"];

export interface PortArrival {
  port: string;
  /** Clock time of arrival in UTC, "HH:MM". */
  clock: string;
  /** Minutes from the earthquake to the first wave. */
  minutes: number;
  /** UTC days between the earthquake's date and the arrival's. */
  daysLater: number;
  distanceKm: number | null;
}

const MINUTE = 60_000;
const DAY = 1440 * MINUTE;

/** Ports in order of arrival, soonest first. */
export function portArrivals(travel: TravelTimes, origin: string): PortArrival[] {
  const start = Date.parse(origin);
  return Object.entries(travel.arrival_times)
    .map(([port, text]) => {
      const at = Date.parse(text);
      return {
        port,
        clock: new Date(at).toISOString().slice(11, 16),
        minutes: Math.round((at - start) / MINUTE),
        daysLater: Math.floor(at / DAY) - Math.floor(start / DAY),
        distanceKm: travel.distances[port] ?? null,
      };
    })
    .sort((a, b) => a.minutes - b.minutes);
}

/** "19 min", "2 h", "2 h 56 min". */
export function formatDuration(minutes: number): string {
  const total = Math.max(0, Math.round(minutes));
  const h = Math.floor(total / 60);
  const m = total % 60;
  if (h === 0) return `${m} min`;
  return m === 0 ? `${h} h` : `${h} h ${m} min`;
}
