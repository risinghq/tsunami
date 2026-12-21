import { createLocalJWKSet, exportJWK, generateKeyPair, SignJWT } from "jose";
import { afterAll, beforeEach, describe, expect, it, vi } from "vitest";

import { openTestDatabase } from "../../../../test/d1.ts";
import { release } from "#lib/server/db/schema.js";

import { newestRelease, registerRelease, released, retireOlderReleases } from "./releases.js";

const mocks = vi.hoisted(() => ({ env: {} as Record<string, unknown> }));
vi.mock("cloudflare:workers", () => ({ env: mocks.env }));

const { db, env, close } = await openTestDatabase();
Object.assign(mocks.env, env);
afterAll(close);

const AUDIENCE = "https://tsunami.rising.sh";
const SHA = "0123456789abcdef0123456789abcdef01234567";
const DIGEST = `sha256:${"a".repeat(64)}`;
const NOW = new Date("2026-12-17T03:00:00Z");

const { privateKey, publicKey } = await generateKeyPair("RS256");
const keys = createLocalJWKSet({ keys: [{ ...(await exportJWK(publicKey)), alg: "RS256" }] });

/** The claims GitHub puts in a token for a run of release.yml on master. */
const MASTER = {
  repository: "risinghq/tsunami",
  job_workflow_ref: "risinghq/tsunami/.github/workflows/release.yml@refs/heads/master",
  sha: SHA,
};

function token(claims: Record<string, unknown>, audience = AUDIENCE) {
  return new SignJWT(claims)
    .setProtectedHeader({ alg: "RS256" })
    .setIssuer("https://token.actions.githubusercontent.com")
    .setAudience(audience)
    .setIssuedAt()
    .setExpirationTime("5m")
    .sign(privateKey);
}

function register(bearer: string, digest = DIGEST, at = NOW) {
  const request = new Request(`${AUDIENCE}/api/releases`, {
    method: "POST",
    headers: { authorization: `Bearer ${bearer}`, "content-type": "application/json" },
    body: JSON.stringify({ digest }),
  });
  return registerRelease(request, AUDIENCE, at, keys);
}

describe("registering a release", () => {
  beforeEach(() => db.delete(release));

  it("records the commit of a release run on master or a version tag", async () => {
    const response = await register(await token(MASTER));
    expect(response.status).toBe(201);
    expect(await response.json()).toEqual({ revision: SHA, digest: DIGEST });
    expect(await released(SHA)).toBe(true);

    const tag = {
      ...MASTER,
      job_workflow_ref: "risinghq/tsunami/.github/workflows/release.yml@refs/tags/v0.5.0",
    };
    const rebuilt = `sha256:${"b".repeat(64)}`;
    expect((await register(await token(tag), rebuilt)).status).toBe(201);
    expect(await db.select().from(release)).toEqual([
      { revision: SHA, digest: rebuilt, createdAt: NOW, retiredAt: null },
    ]);
  });

  it("retires every release but the newest, and keeps a retired commit retired when rebuilt", async () => {
    const fixed = { ...MASTER, sha: "f".repeat(40) };
    const minutes = (count: number) => new Date(NOW.getTime() + count * 60_000);
    expect(await retireOlderReleases(NOW)).toBe(0);

    await register(await token(MASTER));
    await register(await token(fixed), DIGEST, minutes(1));
    expect(await retireOlderReleases(minutes(2))).toBe(1);
    expect(await released(SHA)).toBe(false);
    expect(await released(fixed.sha)).toBe(true);

    await register(await token(MASTER), DIGEST, minutes(3));
    expect(await released(SHA)).toBe(false);
    expect(await newestRelease()).toBe(fixed.sha);
  });

  it("names the commit built last as the newest, also when it was built before", async () => {
    const later = { ...MASTER, sha: "f".repeat(40) };
    const minutes = (count: number) => new Date(NOW.getTime() + count * 60_000);
    expect(await newestRelease()).toBeNull();

    await register(await token(MASTER));
    await register(await token(later), DIGEST, minutes(1));
    expect(await newestRelease()).toBe(later.sha);

    await register(await token(MASTER), DIGEST, minutes(2));
    expect(await newestRelease()).toBe(SHA);
  });

  it.each([
    ["another repository", { ...MASTER, repository: "someone/tsunami" }, AUDIENCE],
    [
      "another workflow",
      {
        ...MASTER,
        job_workflow_ref: "risinghq/tsunami/.github/workflows/ci.yml@refs/heads/master",
      },
      AUDIENCE,
    ],
    [
      "a pull request branch",
      { ...MASTER, job_workflow_ref: `${MASTER.job_workflow_ref.split("@")[0]}@refs/pull/9/merge` },
      AUDIENCE,
    ],
    ["another audience", MASTER, "https://example.com"],
  ])("refuses a token from %s", async (_, claims, audience) => {
    expect((await register(await token(claims, audience))).status).toBe(401);
    expect(await released(SHA)).toBe(false);
  });

  it("refuses a token another key signed", async () => {
    const other = await generateKeyPair("RS256");
    const forged = await new SignJWT(MASTER)
      .setProtectedHeader({ alg: "RS256" })
      .setIssuer("https://token.actions.githubusercontent.com")
      .setAudience(AUDIENCE)
      .setExpirationTime("5m")
      .sign(other.privateKey);
    expect((await register(forged)).status).toBe(401);
  });

  it("refuses a body without an image digest", async () => {
    expect((await register(await token(MASTER), "latest")).status).toBe(422);
    expect(await released(SHA)).toBe(false);
  });
});
