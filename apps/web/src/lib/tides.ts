import { z } from "zod";

/**
 * The tide a reading is taken against: the one predicted for the event, or
 * the gauge's mean high water, a cautious level for planning a scenario.
 */
export type TideBasis = "predicted" | "mhw";

/** A station's sea level with one basis of tide under the wave. */
export interface TideLevel {
  /** The tide when the wave arrives, or null if it never came. */
  arrival: number | null;
  /** The highest sea level of tide and wave together. */
  highest: number;
}

/** The tide at one station, from `tides.json`. Heights are metres about mean sea level. */
export interface StationTide {
  name: string;
  gauge: string;
  /** Mean high water at the station's gauge. */
  mhw: number;
  /** Predicted tide at each of the station record's times. */
  series: number[];
  levels: Record<TideBasis, TideLevel>;
}

export interface Tides {
  /** The UTC instant the tide was predicted from. */
  origin: string;
  stations: StationTide[];
}

const levelSchema = z.object({ arrival: z.number().nullable(), highest: z.number() });

const tidesSchema = z.object({
  origin: z.iso.datetime({ offset: true }),
  stations: z.array(
    z.object({
      name: z.string(),
      gauge: z.string(),
      mhw: z.number(),
      series: z.array(z.number()),
      levels: z.object({ predicted: levelSchema, mhw: levelSchema }),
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

export interface StationLevel extends TideLevel {
  /** The tide at each time of the record. */
  tide: number[];
}

/** A station's sea level with the tide of `basis` under the wave. */
export function stationLevel(tide: StationTide, basis: TideBasis): StationLevel {
  const series = basis === "predicted" ? tide.series : tide.series.map(() => tide.mhw);
  return { ...tide.levels[basis], tide: series };
}
