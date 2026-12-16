import { readdirSync, readFileSync } from "node:fs";

import { drizzle } from "drizzle-orm/d1";
import { Miniflare } from "miniflare";

import * as schema from "../src/lib/server/db/schema.ts";

const MIGRATIONS = new URL("../drizzle/", import.meta.url);

/**
 * An empty in-memory D1 and R2 bucket, as the Worker sees them, with the
 * committed migrations applied unless `migrate` is false. `env` holds the raw
 * bindings for a test that mocks `cloudflare:workers` with them.
 */
export async function openTestDatabase({ migrate = true } = {}) {
  const miniflare = new Miniflare({
    workers: [
      {
        config: {
          name: "test",
          compatibilityDate: "2026-10-01",
          manifest: {
            mainModule: "index.js",
            modules: { "index.js": { type: "esm", contents: "export default {}" } },
          },
          env: { DB: { type: "d1", id: "test" }, FILES: { type: "r2", name: "test" } },
        },
      },
    ],
  });
  const d1 = await miniflare.getD1Database("DB");
  const files = await miniflare.getR2Bucket("FILES");
  const statements = readdirSync(MIGRATIONS)
    .filter((name) => name.endsWith(".sql"))
    .toSorted()
    .flatMap((name) =>
      readFileSync(new URL(name, MIGRATIONS), "utf8").split("--> statement-breakpoint"),
    );
  if (migrate) await d1.batch(statements.map((statement) => d1.prepare(statement)));
  const db = drizzle(d1, { schema });
  // workerd stores a request body of known length as a stream; Miniflare's proxy from node
  // refuses every stream, so this buffers one first.
  const put: typeof files.put = async (key, value, options) =>
    files.put(
      key,
      value instanceof ReadableStream ? await new Response(value).arrayBuffer() : value,
      options,
    );
  return {
    db,
    env: {
      DB: d1,
      FILES: new Proxy(files, {
        get: (target, name) => (name === "put" ? put : (Reflect.get(target, name) as unknown)),
      }),
    },
    /** An account `id`, which a simulation row's owner must be. */
    addUser: (id: string) =>
      db.insert(schema.user).values({ id, name: id, email: `${id}@example.com` }),
    close: () => miniflare.dispose(),
  };
}
