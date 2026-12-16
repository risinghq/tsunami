import { error } from "@sveltejs/kit";
import { desc, eq } from "drizzle-orm";

import type { Quake, QuakeDetail } from "#lib/schema/quake.js";
import { db } from "#lib/server/db/index.js";
import { quake } from "#lib/server/db/schema.js";

/** IGP's event number from a route parameter; anything else is a missing page. */
export function quakeNumber(param: string): number {
  if (!/^\d{1,9}$/u.test(param)) error(404, "Sismo no encontrado");
  return Number(param);
}

/** R2 key of a quake's file. */
export function quakeKey(number: number, name: string): string {
  return `quakes/${number}/${name}`;
}

/** Every mapped earthquake, newest first. */
export async function listQuakes(): Promise<Quake[]> {
  const rows = await db.select({ summary: quake.summary }).from(quake).orderBy(desc(quake.origin));
  return rows.map((row) => row.summary);
}

/** One quake, with the documents its map draws from (grid headers, stations). */
export async function getQuake(number: number): Promise<QuakeDetail> {
  const row = await db.query.quake.findFirst({ where: eq(quake.number, number) });
  if (row === undefined) error(404, "Sismo no encontrado");
  return { ...row.summary, documents: row.documents };
}

/** Store a quake the quakes service mapped, replacing an earlier map of it. */
export async function putQuake({ documents, ...summary }: QuakeDetail): Promise<void> {
  // One format, so the origin column sorts by time.
  const origin = new Date(summary.origin).toISOString();
  const row = { number: summary.number, origin, summary: { ...summary, origin }, documents };
  await db.insert(quake).values(row).onConflictDoUpdate({ target: quake.number, set: row });
}
