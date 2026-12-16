import { COMPUTE_API_TOKEN } from "$app/env/private";
import { error } from "@sveltejs/kit";

const encoder = new TextEncoder();

async function digest(value: string): Promise<Uint8Array> {
  return new Uint8Array(await crypto.subtle.digest("SHA-256", encoder.encode(value)));
}

/**
 * Admits the compute services, which send the shared compute token as a
 * bearer. Partner workers hold their own tokens and are refused here. Both
 * sides are hashed first so the comparison takes the same time for any guess.
 */
export async function requireService(request: Request): Promise<void> {
  const header = request.headers.get("authorization") ?? "";
  const token = header.startsWith("Bearer ") ? header.slice(7) : "";
  if (!COMPUTE_API_TOKEN || !token) error(401, "Missing service token");
  const [given, expected] = await Promise.all([digest(token), digest(COMPUTE_API_TOKEN)]);
  if (!sameBytes(given, expected)) error(401, "Invalid service token");
}

// Both digests are 32 bytes, so this visits every byte whatever the input.
function sameBytes(a: Uint8Array, b: Uint8Array): boolean {
  return a.reduce((difference, byte, index) => difference | (byte ^ b[index]), 0) === 0;
}
