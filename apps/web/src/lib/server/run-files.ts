import { error } from "@sveltejs/kit";
import { env } from "cloudflare:workers";

import type { Simulation } from "#lib/server/db/schema.js";
import { type OutputSpec, outputSpec } from "#lib/server/jobs/output-specs.js";

export const MISSING = "Este resultado no está disponible.";

type StoredRun = Pick<Simulation, "documents" | "calculation" | "travelTimes">;

interface Served {
  /** The R2 key of an object output. */
  key: (spec: OutputSpec) => string;
  /** The name a browser saves the file under. */
  filename: (spec: OutputSpec) => string;
  cacheControl: string;
}

/**
 * Answer one output of a run. An object output streams from R2 as stored, gzipped or not; a
 * document or result comes from the row. The caller has checked that the run lists `name`.
 */
export async function runFile(run: StoredRun, name: string, served: Served): Promise<Response> {
  const spec = outputSpec(name);
  if (spec === undefined) error(404, MISSING);
  const headers = new Headers({
    "content-type": spec.contentType,
    "content-disposition": `attachment; filename="${served.filename(spec)}"`,
    "cache-control": served.cacheControl,
  });
  if (spec.storage !== "object") {
    const value = rowValue(run, spec);
    if (value === undefined || value === null) error(404, MISSING);
    return new Response(JSON.stringify(value), { headers });
  }
  const object = await env.FILES.get(served.key(spec));
  if (object === null) error(404, MISSING);
  const encoding = object.httpMetadata?.contentEncoding;
  if (encoding === undefined) return new Response(object.body, { headers });
  // The stored bytes are already gzipped; the runtime must not encode them again.
  headers.set("content-encoding", encoding);
  return new Response(object.body, { headers, encodeBody: "manual" });
}

function rowValue(run: StoredRun, spec: OutputSpec): unknown {
  if (spec.storage === "document") return run.documents[spec.name];
  return spec.name === "calculation" ? run.calculation : run.travelTimes;
}
