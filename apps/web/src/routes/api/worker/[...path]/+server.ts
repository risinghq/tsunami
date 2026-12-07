import { error } from "@sveltejs/kit";
import { COMPUTE_API_URL } from "$app/env/private";

import type { RequestHandler } from "./$types";

// Remote workers reach the compute API through the public site, so they need
// no tunnel route of their own. Only the worker's own Authorization header
// crosses: never the compute API token, and never the browser's cookies.
const PATH = /^[a-z0-9-]+(?:\/[a-z0-9-]+)*$/u;

const forward: RequestHandler = async ({ params, request, url, fetch }) => {
  if (!COMPUTE_API_URL) error(503, "COMPUTE_API_URL is not set");
  if (!PATH.test(params.path)) error(404);

  const headers = new Headers();
  for (const name of ["authorization", "content-type"]) {
    const value = request.headers.get(name);
    if (value !== null) headers.set(name, value);
  }
  const target = `${COMPUTE_API_URL.replace(/\/$/u, "")}/api/v1/worker/${params.path}${url.search}`;
  const response = await fetch(target, {
    method: request.method,
    headers,
    body: request.method === "GET" ? undefined : await request.arrayBuffer(),
  });

  const passed = new Headers();
  const type = response.headers.get("content-type");
  if (type !== null) passed.set("content-type", type);
  passed.set("cache-control", "no-store");
  return new Response(response.body, { status: response.status, headers: passed });
};

export const GET = forward;
export const POST = forward;
