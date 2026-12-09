import type { Quake } from "@tsdhn/api-client";

import { formatCoordinates, formatMagnitude } from "#lib/format.js";
import { formatAcceleration, formatDepth, formatIntensity } from "#lib/quakes.js";
import { type AtomEntry, atomResponse } from "#lib/server/atom.js";
import { listQuakes } from "#lib/server/quakes.js";

import type { RequestHandler } from "./$types";

/** The newest quakes a reader's client fetches; older ones stay on the list page. */
const ENTRIES = 50;

// IGP's permission to republish covers derived values cited with a link to ACELDAT
// (docs/quakes.md, "Data use"). Feed readers often hide <rights>, so each entry cites it too.
const SOURCE =
  "Fuente: Red Acelerográfica Nacional del IGP (ACELDAT), https://www.igp.gob.pe/servicios/aceldat-peru/";
const RIGHTS = `${SOURCE}. Valores derivados por Tsunami, no son reportes oficiales del IGP.`;

function summary(quake: Quake): string {
  const parts = [
    `${formatDepth(quake.depth)} de profundidad`,
    `${quake.stations} ${quake.stations === 1 ? "estación" : "estaciones"}`,
  ];
  if ((quake.error ?? "") === "") {
    if (typeof quake.largest_intensity === "number") {
      parts.push(`intensidad máxima ${formatIntensity(quake.largest_intensity)}`);
    }
    if (typeof quake.largest_pga === "number")
      parts.push(`PGA ${formatAcceleration(quake.largest_pga)}`);
  } else {
    parts.push("sin mapa de sacudimiento");
  }
  return `${parts.join(" · ")}. ${SOURCE}`;
}

function entry(quake: Quake, origin: string): AtomEntry {
  const link = `${origin}/quakes/${quake.number}`;
  return {
    id: link,
    title: `Sismo M ${formatMagnitude(quake.magnitude)} · ${formatCoordinates(quake.lat, quake.lon)}`,
    link,
    published: quake.origin,
    updated: quake.mapped_at,
    summary: summary(quake),
  };
}

export const GET: RequestHandler = async ({ fetch, url }) => {
  const quakes = await listQuakes(fetch);
  return atomResponse({
    title: "Sismos · Tsunami",
    subtitle: "Sismos que registró la red acelerográfica del IGP, con su mapa de sacudimiento.",
    self: `${url.origin}/quakes/feed.xml`,
    alternate: `${url.origin}/quakes`,
    rights: RIGHTS,
    entries: quakes.slice(0, ENTRIES).map((quake) => entry(quake, url.origin)),
  });
};
