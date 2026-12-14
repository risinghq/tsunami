import { readdirSync, readFileSync } from "node:fs";

import { drizzle } from "drizzle-orm/d1";
import { Miniflare } from "miniflare";

import * as schema from "../src/lib/server/db/schema.ts";

const MIGRATIONS = new URL("../drizzle/", import.meta.url);

/** An empty in-memory D1, as the Worker sees it, with the committed migrations applied. */
export async function openTestDatabase() {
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
          env: { DB: { type: "d1", id: "test" } },
        },
      },
    ],
  });
  const d1 = await miniflare.getD1Database("DB");
  const statements = readdirSync(MIGRATIONS)
    .filter((name) => name.endsWith(".sql"))
    .toSorted()
    .flatMap((name) =>
      readFileSync(new URL(name, MIGRATIONS), "utf8").split("--> statement-breakpoint"),
    );
  await d1.batch(statements.map((statement) => d1.prepare(statement)));
  return { db: drizzle(d1, { schema }), close: () => miniflare.dispose() };
}
