import { COASTS } from "#lib/coasts.js";
import type { Problem } from "#lib/components/ui/ErrorSummary.svelte";
import {
  type Datum,
  type EarthquakeForm,
  earthquakeSchema,
  type Point,
  pointSchema,
} from "#lib/schema/earthquake.js";
import type { Model } from "#lib/schema/model.js";

export type NumberKey = "magnitude" | "depth" | "latitude" | "longitude";

interface NumberField {
  key: NumberKey;
  label: string;
  hint: string;
  /** A coordinate, which may end in a hemisphere letter. */
  hemisphere: boolean;
}

export const NUMBER_FIELDS: readonly NumberField[] = [
  { key: "magnitude", label: "Magnitud (Mw)", hint: "De 6.5 a 9.5", hemisphere: false },
  { key: "depth", label: "Profundidad del foco (km)", hint: "De 0 a 700", hemisphere: false },
  {
    key: "latitude",
    label: "Latitud (grados)",
    hint: "Sur es negativo: -12.05 o 12.05 S",
    hemisphere: true,
  },
  {
    key: "longitude",
    label: "Longitud (grados)",
    hint: "Oeste es negativo: -77.04 o 77.04 O",
    hemisphere: true,
  },
];

export const MODEL_CHOICES: { value: Model; title: string; text: string }[] = [
  {
    value: "forecast",
    title: "Pronóstico",
    text: "Listo en unos minutos, con mapas y mareogramas.",
  },
  {
    value: "legacy",
    title: "DHN",
    text: "El procedimiento de la DHN. Tarda unos 15 minutos y suma los informes en PDF.",
  },
];

/** The coast choice of a run without a flood, which the form holds as null. */
export const NO_COAST = "none";

export const COAST_CHOICES: { value: string; title: string }[] = [
  { value: NO_COAST, title: "Ninguna" },
  ...COASTS.map(({ id, name }) => ({ value: id, title: name })),
];

/** The still sea a flood starts from, the planning choice first. */
export const DATUM_CHOICES: { value: Datum; title: string; text: string }[] = [
  {
    value: "mhw",
    title: "Pleamar media",
    text: "El promedio de las mareas altas. Es lo prudente para planificar.",
  },
  {
    value: "msl",
    title: "Nivel medio del mar",
    text: "El promedio de todas las horas, unos 30 cm más bajo.",
  },
];

/** The form's fields in reading order, each with the input its error links to. */
const FIELD_INPUTS = [
  ...NUMBER_FIELDS.map(({ key }) => ({ key, id: key })),
  { key: "datetime", id: "datetime" },
  { key: "model", id: "model-forecast" },
  { key: "coast", id: `coast-${NO_COAST}` },
  // Every coast offers DeltaDTM.
  { key: "terrain", id: "terrain-deltadtm" },
  { key: "datum", id: "datum-mhw" },
] as const;

export type PointErrors = Record<number, Partial<Record<keyof Point, string[]>> | undefined>;

type FormErrors = Partial<Record<(typeof FIELD_INPUTS)[number]["key"], string[]>> & {
  points?: PointErrors;
};

/** The first error of each input, in the order the form shows them. */
export function formProblems(errors: FormErrors, pointCount: number): Problem[] {
  const inputs = FIELD_INPUTS.map(({ key, id }) => ({ id, text: errors[key]?.[0] }));
  // The form offers no row past the limit, so only the rows' own errors can show.
  const points = Array.from({ length: pointCount }, (_, i) =>
    (["name", "lat", "lon"] as const).map((key) => ({
      id: `point-${i}-${key}`,
      text: errors.points?.[i]?.[key]?.[0],
    })),
  );
  return [...inputs, ...points.flat()].flatMap(({ id, text }) =>
    text === undefined ? [] : [{ id, text }],
  );
}

/** The points whose row is complete, for the map and the estimate. */
export function completePoints(points: readonly Point[]): Point[] {
  return points.filter((point) => pointSchema.safeParse(point).success);
}

/**
 * The quake to estimate, or null while its own fields are incomplete. A point still being
 * typed must not blank the estimate, so it takes the complete ones only, and none when two
 * share a name.
 */
export function completeQuake(values: EarthquakeForm): EarthquakeForm | null {
  const withPoints = { ...values, points: completePoints(values.points ?? []) };
  return (
    earthquakeSchema.safeParse(withPoints).data ??
    earthquakeSchema.safeParse({ ...values, points: [] }).data ??
    null
  );
}
