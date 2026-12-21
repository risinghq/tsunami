import { and, desc, eq, isNull, ne } from "drizzle-orm";
import { createRemoteJWKSet, type JWTVerifyGetKey, jwtVerify } from "jose";
import { z } from "zod";

import { db } from "#lib/server/db/index.js";
import { release } from "#lib/server/db/schema.js";

/**
 * The worker images the release workflow built and signed, by the commit each was built from. The
 * workflow proves itself with the OIDC token GitHub Actions issues to a job: only a run of
 * release.yml in this repository, on master or a version tag, may add a row, and the commit is
 * the token's own `sha` claim. A worker reports its commit on every claim. The report proves an
 * honest machine runs a signed build; a machine that lies is caught by the recompute in verify.ts.
 */

const ISSUER = "https://token.actions.githubusercontent.com";
const WORKFLOW = "risinghq/tsunami/.github/workflows/release.yml@";
const githubKeys = createRemoteJWKSet(new URL(`${ISSUER}/.well-known/jwks`));

const claimsSchema = z.object({
  repository: z.literal("risinghq/tsunami"),
  job_workflow_ref: z
    .string()
    .refine(
      (ref) =>
        ref.startsWith(WORKFLOW) &&
        /^(refs\/heads\/master|refs\/tags\/v[^/]+)$/u.test(ref.slice(WORKFLOW.length)),
    ),
  sha: z.string().regex(/^[0-9a-f]{40}$/u),
});

const bodySchema = z.object({ digest: z.string().regex(/^sha256:[0-9a-f]{64}$/u) });

/**
 * The commit a release-workflow token was issued for, or null when the token is not one. `keys`
 * defaults to GitHub's published key set.
 */
async function releaseCommit(
  token: string,
  audience: string,
  keys: JWTVerifyGetKey = githubKeys,
): Promise<string | null> {
  const verified = await jwtVerify(token, keys, { issuer: ISSUER, audience }).catch(() => null);
  const claims = claimsSchema.safeParse(verified?.payload);
  return claims.success ? claims.data.sha : null;
}

/**
 * POST /api/releases: record the image digest the calling release run built. The run moved the
 * `master` image tag to it first, so a commit built again becomes the newest release again.
 */
export async function registerRelease(
  request: Request,
  audience: string,
  now: Date,
  keys?: JWTVerifyGetKey,
): Promise<Response> {
  const header = request.headers.get("authorization") ?? "";
  const token = header.startsWith("Bearer ") ? header.slice(7) : "";
  const revision = token ? await releaseCommit(token, audience, keys) : null;
  if (revision === null) {
    return Response.json({ detail: "A release workflow token is required" }, { status: 401 });
  }
  const body = bodySchema.safeParse(await request.json().catch(() => undefined));
  if (!body.success) return Response.json({ detail: body.error.message }, { status: 422 });
  await db
    .insert(release)
    .values({ revision, digest: body.data.digest, createdAt: now })
    .onConflictDoUpdate({
      target: release.revision,
      set: { digest: body.data.digest, createdAt: now },
    });
  return Response.json({ revision, digest: body.data.digest }, { status: 201 });
}

/** Whether the release workflow registered an image built from `revision` and no admin retired it. */
export async function released(revision: string): Promise<boolean> {
  const row = await db.query.release.findFirst({
    where: and(eq(release.revision, revision), isNull(release.retiredAt)),
  });
  return row !== undefined;
}

/**
 * The commit of the newest release no admin retired, or null before the first one. Workers that
 * update themselves move to it.
 */
export async function newestRelease(): Promise<string | null> {
  const row = await db.query.release.findFirst({
    where: isNull(release.retiredAt),
    orderBy: desc(release.createdAt),
  });
  return row?.revision ?? null;
}

/**
 * Retire every release but the newest, so a worker runs jobs only once it has updated to it. A
 * retired commit built again stays retired. Returns how many releases it retired.
 */
export async function retireOlderReleases(now: Date): Promise<number> {
  const newest = await newestRelease();
  if (newest === null) return 0;
  const retired = await db
    .update(release)
    .set({ retiredAt: now })
    .where(and(isNull(release.retiredAt), ne(release.revision, newest)))
    .returning({ revision: release.revision });
  return retired.length;
}
