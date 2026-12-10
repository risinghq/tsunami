import { type PreviewQuake, previewQuakes } from "./quake-files.js";

export const QUAKE_FILES_PREFIX = "/_preview/quake-files/";

const QUAKE_ROUTE = /^\/api\/v1\/quakes\/(\d+)(?:\/files\/([^/]+))?$/u;

/** Every file but the grids' bytes, parsed, as the compute API keeps them in `compute.quakes`. */
function documents(quake: PreviewQuake): Record<string, unknown> {
  return Object.fromEntries(
    Object.entries(quake.files)
      .filter(([name]) => !name.endsWith(".u16"))
      .map(([name, output]) => [name, JSON.parse(Buffer.from(output.body).toString())]),
  );
}

/** A quake's detail, a redirect to one of its files, or undefined for another path. */
function quakeRoute(quakes: PreviewQuake[], path: string): Response | undefined {
  const match = QUAKE_ROUTE.exec(path);
  if (match === null) return undefined;
  const [, number, encoded] = match;
  const name = encoded === undefined ? undefined : decodeURIComponent(encoded);
  const found = quakes.find((quake) => String(quake.summary.number) === number);
  if (found === undefined) return Response.json({ detail: "Quake not found" }, { status: 404 });
  if (name === undefined) return Response.json({ ...found.summary, documents: documents(found) });
  if (!(name in found.files)) return Response.json({ detail: "File not found" }, { status: 404 });
  const location = `${QUAKE_FILES_PREFIX}${number}/${encodeURIComponent(name)}`;
  return new Response(null, { status: 307, headers: { location } });
}

function quakeFile(quakes: PreviewQuake[], pathname: string): Response {
  const [number, name] = pathname.slice(QUAKE_FILES_PREFIX.length).split("/");
  const quake = quakes.find((candidate) => String(candidate.summary.number) === number);
  const output = name === undefined ? undefined : quake?.files[decodeURIComponent(name)];
  if (output === undefined) return Response.json({ detail: "Not found" }, { status: 404 });
  return new Response(output.body, { headers: { "content-type": output.content_type } });
}

/** The quake routes of the compute API, with quakes built on first use. */
export function createQuakePreview() {
  let quakes: PreviewQuake[] | undefined;
  const quakesNow = () => (quakes ??= previewQuakes());

  /** The response for a quake route, or undefined for any other path. */
  function api(path: string): Response | undefined {
    if (path === "/api/v1/quakes") {
      return Response.json({ quakes: quakesNow().map((quake) => quake.summary) });
    }
    return quakeRoute(quakesNow(), path);
  }

  return { api, file: (pathname: string) => quakeFile(quakesNow(), pathname) };
}
