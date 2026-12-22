import { z } from "zod";

import { mechanismSchema } from "./forecast.js";
import type { Quake } from "./quake.js";
import { coastById } from "#lib/coasts.js";
import { STATIONS } from "#lib/stations.js";

/**
 * The model bathymetry spans these bounds. Outside them the compute service
 * still answers, by extrapolating, so the form rejects such points instead.
 */
const MODEL_DOMAIN = {
  latitude: { min: -60, max: 61 },
  /** Longitudes between these limits fall outside the Pacific grid. */
  longitude: { westMax: -62, eastMin: 130 },
} as const;

function isInModelLongitude(longitude: number): boolean {
  return longitude <= MODEL_DOMAIN.longitude.westMax || longitude >= MODEL_DOMAIN.longitude.eastMin;
}

/**
 * A missing value asks for it; text that is no number (NaN from the form) shows an example.
 * Each message names its field, because the error summary lists it apart from the input.
 */
const number = (field: string, example: string) =>
  z.number({
    error: (issue) =>
      issue.input === undefined || issue.input === null
        ? `Indique ${field}`
        : `Escriba ${field} como número, por ejemplo ${example}`,
  });

export const MAX_POINTS = 5;

/**
 * Points must lie inside the box the stations span, so they never widen the forecast's domain
 * and coarsen its grid. packages/tsdhn/tsdhn/domain.py derives the same box from the same file.
 */
export const POINT_BOUNDS = {
  lat: {
    min: Math.min(...STATIONS.map((s) => s.lat)),
    max: Math.max(...STATIONS.map((s) => s.lat)),
  },
  lon: {
    min: Math.min(...STATIONS.map((s) => s.lon)),
    max: Math.max(...STATIONS.map((s) => s.lon)),
  },
};

/**
 * Python's casefold for these names: upper case first folds "ß" into "SS", which lower case
 * alone leaves apart.
 */
const fold = (name: string) => name.toUpperCase().toLowerCase();

const outsidePeru = `Fuera de la costa peruana: la latitud va de ${POINT_BOUNDS.lat.min} a ${POINT_BOUNDS.lat.max} y la longitud de ${POINT_BOUNDS.lon.min} a ${POINT_BOUNDS.lon.max}`;

/** A place of the user's own, reported beside the stations. It has no tide gauge. */
export const pointSchema = z.object({
  name: z
    .string()
    .trim()
    .min(1, "Indique el nombre del punto")
    .max(40, "El nombre del punto admite hasta 40 caracteres"),
  lat: number("la latitud del punto", "-12.5")
    .min(POINT_BOUNDS.lat.min, outsidePeru)
    .max(POINT_BOUNDS.lat.max, outsidePeru),
  lon: number("la longitud del punto", "-77.2")
    .min(POINT_BOUNDS.lon.min, outsidePeru)
    .max(POINT_BOUNDS.lon.max, outsidePeru),
});

export type Point = z.infer<typeof pointSchema>;

const TAKEN = new Set(STATIONS.map((station) => fold(station.name)));

/** Results are keyed by name, so a point may repeat neither a station's name nor another point's. */
const pointsSchema = z
  .array(pointSchema)
  .max(MAX_POINTS, `Puede agregar hasta ${MAX_POINTS} puntos`)
  .superRefine((points, ctx) => {
    const taken = new Set(TAKEN);
    points.forEach((point, index) => {
      const key = fold(point.name);
      if (taken.has(key)) {
        ctx.addIssue({
          code: "custom",
          path: [index, "name"],
          message: `El nombre ${point.name} ya está en uso`,
        });
      }
      taken.add(key);
    });
  });

/** The still sea a flood rides on: mean sea level, or the mean high water of the coast's gauge. */
export const DATUMS = ["msl", "mhw"] as const;
export type Datum = (typeof DATUMS)[number];

/**
 * A coast to flood after the forecast, and an elevation model the catalogue has for it. An input
 * without a datum floods from mean sea level.
 */
const floodSchema = z
  .object({ coast: z.string(), terrain: z.string(), datum: z.enum(DATUMS).optional() })
  .refine((flood) => coastById(flood.coast)?.terrains.includes(flood.terrain), {
    message: "No such coast or elevation model",
  });

export const earthquakeSchema = z.object({
  magnitude: number("la magnitud", "7.5")
    .min(6.5, "La magnitud mínima es 6.5 Mw")
    .max(9.5, "La magnitud máxima es 9.5 Mw"),
  depth: number("la profundidad", "10")
    .min(0, "La profundidad no puede ser negativa")
    .max(700, "La profundidad máxima es 700 km"),
  latitude: number("la latitud", "-12.05")
    .min(MODEL_DOMAIN.latitude.min, "Fuera del dominio del modelo: la latitud va de -60 a 61")
    .max(MODEL_DOMAIN.latitude.max, "Fuera del dominio del modelo: la latitud va de -60 a 61"),
  longitude: number("la longitud", "-77.04")
    .min(-180, "La longitud debe estar entre -180 y 180")
    .max(180, "La longitud debe estar entre -180 y 180")
    .refine(isInModelLongitude, "Fuera del dominio del modelo: solo cubre el océano Pacífico"),
  datetime: z
    .string({ error: "Indique la fecha y hora del evento" })
    .refine(isRealDatetime, "Indique la fecha y hora del evento"),
  points: pointsSchema.default([]),
});

/** "YYYY-MM-DDTHH:MM" naming a moment that exists: no month 99, no 31 February. */
function isRealDatetime(text: string): boolean {
  if (!/^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}(:[0-5]\d(\.\d+)?)?$/u.test(text)) return false;
  const minute = text.slice(0, 16);
  const when = new Date(`${minute}:00Z`);
  return !Number.isNaN(when.getTime()) && when.toISOString().slice(0, 16) === minute;
}

export type EarthquakeForm = z.infer<typeof earthquakeSchema>;

/**
 * An event in the model's units, as packages/tsdhn/tsdhn/domain.py EarthquakeInput reads it: Mw,
 * depth h in km, the epicentre and the UTC origin time.
 */
export const earthquakeInputSchema = z.object({
  Mw: z.number(),
  h: z.number(),
  lat0: z.number(),
  lon0: z.number(),
  origin: z.iso.datetime({ offset: true }),
  mechanism: mechanismSchema.nullish(),
  points: pointsSchema.optional(),
  flood: floodSchema.nullish(),
});

export type EarthquakeInput = z.infer<typeof earthquakeInputSchema>;

/** The form value is a zone-less `datetime-local` string that the form labels as UTC. */
export function toEarthquakeInput(values: EarthquakeForm): EarthquakeInput {
  return {
    Mw: values.magnitude,
    h: values.depth,
    lat0: values.latitude,
    lon0: values.longitude,
    origin: `${values.datetime.slice(0, 16)}:00Z`,
    ...(values.points.length > 0 && { points: values.points }),
  };
}

/** Offshore of Lima, near the source of the 1974 earthquake: the case most users test first. */
export const DEFAULT_EPICENTRE = { lat: -12.25, lon: -77.8 } as const;

/** A fresh default per request, so the time is never the server start time. */
export function defaultEarthquake(now = new Date()): EarthquakeForm {
  return {
    magnitude: 7.5,
    depth: 10,
    latitude: DEFAULT_EPICENTRE.lat,
    longitude: DEFAULT_EPICENTRE.lon,
    datetime: now.toISOString().slice(0, 16),
    points: [],
  };
}

/** The form for repeating a stored source with the same event. */
export function earthquakeFromInput(input: EarthquakeInput): EarthquakeForm {
  return {
    magnitude: input.Mw,
    depth: input.h,
    latitude: input.lat0,
    longitude: input.lon0,
    datetime: new Date(input.origin).toISOString().slice(0, 16),
    points: input.points ?? [],
  };
}

/** The form for an IGP quake report, whose depth is in metres. */
export function earthquakeFromQuake(quake: Quake): EarthquakeForm {
  return {
    magnitude: quake.magnitude,
    depth: Math.round(quake.depth / 1000),
    latitude: quake.lat,
    longitude: quake.lon,
    datetime: new Date(quake.origin).toISOString().slice(0, 16),
    points: [],
  };
}

/** The query keys that carry a source in a link, so the estimate on the landing page can hand it to /new. */
const PARAM_KEYS = {
  magnitude: "mw",
  depth: "depth",
  latitude: "lat",
  longitude: "lon",
  datetime: "origin",
} as const;

export function earthquakeParams(values: EarthquakeForm): URLSearchParams {
  return new URLSearchParams({
    [PARAM_KEYS.magnitude]: String(values.magnitude),
    [PARAM_KEYS.depth]: String(values.depth),
    [PARAM_KEYS.latitude]: String(values.latitude),
    [PARAM_KEYS.longitude]: String(values.longitude),
    [PARAM_KEYS.datetime]: values.datetime,
  });
}

/** The source a link carries, or null when any value is missing or the model would refuse it. */
export function earthquakeFromParams(params: URLSearchParams): EarthquakeForm | null {
  const read = (key: string) => {
    const text = params.get(key);
    return text === null || text.trim() === "" ? undefined : Number(text);
  };
  const parsed = earthquakeSchema.safeParse({
    magnitude: read(PARAM_KEYS.magnitude),
    depth: read(PARAM_KEYS.depth),
    latitude: read(PARAM_KEYS.latitude),
    longitude: read(PARAM_KEYS.longitude),
    datetime: params.get(PARAM_KEYS.datetime) ?? undefined,
  });
  return parsed.success ? parsed.data : null;
}

/** Whether the model accepts this source: strong enough and inside its Pacific grid. */
export function canSimulate(values: EarthquakeForm): boolean {
  return earthquakeSchema.safeParse(values).success;
}
