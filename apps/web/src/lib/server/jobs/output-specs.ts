import { z } from "zod";
import catalogue from "../../../../../../packages/tsdhn/tsdhn/data/outputs.json";

/**
 * The files a run can publish. The engine reads the same catalogue. An `object` goes to R2. A
 * `document` is small JSON kept in the row's `documents`. A `result` is the calculation or
 * travel times the row keeps as a column.
 */
const storageSchema = z.enum(["object", "document", "result"]);
export type Storage = z.infer<typeof storageSchema>;

export interface OutputSpec {
  name: string;
  filename: string;
  contentType: string;
  required: boolean;
  storage: Storage;
}

const JSON_TYPE = "application/json";
const BINARY = "application/octet-stream";

const catalogueSchema = z.array(
  z
    .object({
      name: z.string(),
      path: z.string(),
      content_type: z.string(),
      required: z.boolean(),
      storage: storageSchema,
    })
    .transform((entry): OutputSpec => ({
      name: entry.name,
      filename: entry.path.slice(entry.path.lastIndexOf("/") + 1),
      contentType: entry.content_type,
      required: entry.required,
      storage: entry.storage,
    })),
);

const OUTPUT_SPECS: readonly OutputSpec[] = catalogueSchema.parse(catalogue);

const BY_NAME = new Map(OUTPUT_SPECS.map((output) => [output.name, output]));

export function outputSpec(name: string): OutputSpec | undefined {
  return BY_NAME.get(name);
}

export const REQUIRED_OUTPUTS = OUTPUT_SPECS.filter((output) => output.required).map(
  (output) => output.name,
);

const COMPRESSIBLE = new Set([BINARY, JSON_TYPE, "application/geo+json"]);

/**
 * "gzip" for text, JSON and grids, which shrink to a quarter or less; null for PDFs and images,
 * which are compressed already. The worker compresses before upload and R2 keeps the header, so
 * a browser unpacks the file on download.
 */
export function contentEncoding(contentType: string): "gzip" | null {
  return contentType.startsWith("text/") || COMPRESSIBLE.has(contentType) ? "gzip" : null;
}

/**
 * Where R2 keeps a run's object output, by its file name, which is unique across the specs.
 */
export function outputKey(simulationId: string, output: OutputSpec): string {
  return `simulations/${simulationId}/outputs/${output.filename}`;
}

/** Where R2 keeps a forecast's copy of an object output, which outlives the run's retention. */
export function forecastKey(event: string, name: string): string {
  return `forecasts/${event}/${name}`;
}

/** Outputs are deleted this long after a run starts, by the bucket's lifecycle rule. */
const OUTPUT_RETENTION_DAYS = 90;

export function outputsExpiredAt(startedAt: Date | null, now: Date): Date | null {
  if (!startedAt) return null;
  const expiry = new Date(startedAt.getTime() + OUTPUT_RETENTION_DAYS * 86_400_000);
  return expiry <= now ? expiry : null;
}
