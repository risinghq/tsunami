import { z } from "zod";

import type { StationRecord } from "#lib/station-records.js";

/** The tide at one station, from `tides.json`. Heights are metres about mean sea level. */
export interface StationTide {
  name: string;
  gauge: string;
  /** Mean high water at the station's gauge. */
  mhw: number;
  /** Predicted tide when the wave arrives, or null if it never came. */
  arrival: number | null;
  /** Highest sum of predicted tide and wave. */
  highest: number;
  /** Predicted tide at each of the station record's times. */
  series: number[];
}

export interface Tides {
  /** The UTC instant the tide was predicted from. */
  origin: string;
  stations: StationTide[];
}

const tidesSchema = z.object({
  origin: z.iso.datetime({ offset: true }),
  stations: z.array(
    z.object({
      name: z.string(),
      gauge: z.string(),
      mhw: z.number(),
      arrival: z.number().nullable(),
      highest: z.number(),
      series: z.array(z.number()),
    }),
  ),
}) satisfies z.ZodType<Tides>;

/** Reads `tides.json` for a station record with `samples` times. */
export function parseTides(document: unknown, samples: number): Tides {
  const parsed = tidesSchema.safeParse(document);
  if (!parsed.success) throw new Error("The tides are incomplete");
  for (const station of parsed.data.stations) {
    if (station.series.length !== samples) {
      throw new Error(`The tide of ${station.name} does not match its times`);
    }
  }
  return parsed.data;
}

/**
 * The tide a reading is taken against: the one predicted for the event, or
 * the gauge's mean high water, a cautious level for planning a scenario.
 */
export type TideBasis = "predicted" | "mhw";

export interface StationLevel {
  /** The tide when the wave arrives, or null if it never came. */
  tideAtArrival: number | null;
  /** The highest sea level of tide and wave together. */
  highest: number;
  /** The tide at each time of the record. */
  tide: number[];
}

/** A station's sea level with the tide of `basis` under the wave. */
export function stationLevel(
  record: StationRecord,
  tide: StationTide,
  basis: TideBasis,
): StationLevel {
  if (basis === "predicted") {
    return { tideAtArrival: tide.arrival, highest: tide.highest, tide: tide.series };
  }
  return {
    tideAtArrival: record.arrival === null ? null : tide.mhw,
    highest: tide.mhw + record.peak,
    tide: record.series.map(() => tide.mhw),
  };
}
