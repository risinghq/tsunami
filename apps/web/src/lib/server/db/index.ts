import { env } from "cloudflare:workers";
import { drizzle } from "drizzle-orm/d1";

import * as schema from "./schema";

/**
 * `env` cannot be read while SvelteKit analyses the build, so the binding is
 * looked up on each query and not when this module loads.
 */
class LazyDatabase implements D1Database {
  prepare = (query: string) => env.DB.prepare(query);
  batch = <T>(statements: D1PreparedStatement[]) => env.DB.batch<T>(statements);
  exec = (query: string) => env.DB.exec(query);
  withSession = (constraint?: string) => env.DB.withSession(constraint);
  dump = () => Promise.reject(new Error("D1 no longer supports dump()"));
}

export const db = drizzle(new LazyDatabase(), { schema });

export type Database = typeof db;
