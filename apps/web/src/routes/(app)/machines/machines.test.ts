import { isHttpError } from "@sveltejs/kit";
import { eq } from "drizzle-orm";
import { afterAll, describe, expect, it, vi } from "vitest";

import { openTestDatabase } from "../../../../test/d1.ts";
import { job, release, simulation } from "#lib/server/db/schema.js";
import { enqueue } from "#lib/server/jobs/runs.js";

import { POST as enrollRoute } from "../../api/worker/enroll/+server";
import { POST as claimRoute } from "../../api/worker/jobs/claim/+server";
import { actions as adminActions } from "../admin/+page.server";
import { actions, load } from "./+page.server";

const mocks = vi.hoisted(() => ({ env: {} as Record<string, unknown>, requireRelease: "" }));
vi.mock("cloudflare:workers", () => ({ env: mocks.env }));
vi.mock("$app/env/private", () => ({
  ADMIN_EMAILS: "ops@example.com",
  get REQUIRE_RELEASE() {
    return mocks.requireRelease;
  },
}));

const { db, env, addUser, close } = await openTestDatabase();
Object.assign(mocks.env, env);
afterAll(close);

const ORIGIN = "https://web.example";
const admin = { id: "admin", email: "ops@example.com", emailVerified: true };
const lender = { id: "lender", email: "ana@example.com", emailVerified: true };
const other = { id: "other", email: "luis@example.com", emailVerified: true };
await Promise.all([admin, lender, other].map((user) => addUser(user.id)));

async function statusOf(run: unknown): Promise<number> {
  try {
    await run;
  } catch (caught) {
    if (isHttpError(caught)) return caught.status;
    throw caught;
  }
  throw new Error("expected an HTTP error");
}

function form(user: object | undefined, fields: Record<string, string>) {
  const body = new FormData();
  for (const [name, value] of Object.entries(fields)) body.set(name, value);
  const request = new Request(`${ORIGIN}/machines`, { method: "POST", body });
  return { locals: { user }, request } as never;
}

type Lent = {
  lent: {
    workers: { worker_id: string; approved_at: string | null; revoked_at: string | null }[];
    open_enrollments: unknown[];
  };
};
const page = async (user: object) =>
  (await load({ locals: { user }, url: new URL(`${ORIGIN}/machines`) } as never)) as Lent;

/** Create a code on the machines page as `user` and enroll a worker with it. */
async function lend(user: object, name: string) {
  const created = await actions.create(form(user, { institution: "Colegio Andino" }));
  const { code } = (created as { enrollment: { code: string } }).enrollment;
  const enrolled = await enrollRoute({
    request: new Request(`${ORIGIN}/api/worker/enroll`, {
      method: "POST",
      body: JSON.stringify({ code, name }),
    }),
  } as never);
  return (await enrolled.json()) as { worker_id: string; token: string };
}

const claim = (token: string, revision?: string) =>
  claimRoute({
    request: new Request(`${ORIGIN}/api/worker/jobs/claim`, {
      method: "POST",
      headers: { authorization: `Bearer ${token}` },
      body: JSON.stringify({ host: "node", protocol: 3, revision, kinds: ["wave", "flood"] }),
    }),
  } as never);

/** Claim a job and read back which run it belongs to. */
async function claimedJob(token: string, revision?: string) {
  const { job_id: id } = (await (await claim(token, revision)).json()) as { job_id: string };
  const [row] = await db
    .select({ kind: job.kind, simulationId: job.simulationId })
    .from(job)
    .where(eq(job.id, id));
  return row;
}

const INPUT = { Mw: 8.4, h: 25, lat0: -12.1, lon0: -77.2, origin: "2026-10-09T09:30:00Z" };

describe("machines page", () => {
  it("needs a signed-in account", async () => {
    expect(await statusOf(load({ locals: {}, url: new URL(ORIGIN) } as never))).toBe(401);
    expect(await statusOf(actions.create(form(undefined, { institution: "IGP" })))).toBe(401);
    expect(await statusOf(actions.remove(form(undefined, { worker_id: "any" })))).toBe(401);
  });

  it("refuses a blank name and issues no code", async () => {
    expect(await actions.create(form(other, { institution: "  " }))).toMatchObject({
      status: 400,
    });
    expect((await page(other)).lent.open_enrollments).toEqual([]);
  });

  it("holds a lent machine until an admin approves it, then hands it runs", async () => {
    const machine = await lend(lender, "aula-3");
    expect((await page(lender)).lent.workers).toEqual([
      expect.objectContaining({ worker_id: machine.worker_id, approved_at: null }),
    ]);

    await enqueue({ id: "run-1", userId: "admin", params: INPUT, model: "forecast" }, new Date());
    expect((await claim(machine.token)).status).toBe(204);

    expect(await adminActions.approve(form(admin, { worker_id: machine.worker_id }))).toEqual({
      approved: machine.worker_id,
    });
    expect(await claimedJob(machine.token)).toEqual({ kind: "wave", simulationId: "run-1" });

    const flood = { coast: "callao", terrain: "glo30" };
    await enqueue(
      { id: "run-flood", userId: "admin", params: { ...INPUT, flood }, model: "forecast" },
      new Date(),
    );
    expect(await claimedJob(machine.token)).toEqual({ kind: "wave", simulationId: "run-flood" });
    expect((await claim(machine.token)).status).toBe(204);
    await db.delete(simulation).where(eq(simulation.id, "run-flood"));
  });

  it("hands runs only to a machine on a registered release when releases are required", async () => {
    const signer = { id: "signer", email: "rosa@example.com", emailVerified: true };
    await addUser(signer.id);
    const machine = await lend(signer, "aula-signed");
    await adminActions.approve(form(admin, { worker_id: machine.worker_id }));
    await enqueue(
      { id: "run-signed", userId: "admin", params: INPUT, model: "forecast" },
      new Date(),
    );
    const registered = "a".repeat(40);
    await db
      .insert(release)
      .values({ revision: registered, digest: "sha256:1", createdAt: new Date() });
    mocks.requireRelease = "1";
    try {
      expect((await claim(machine.token)).status).toBe(426);
      expect((await claim(machine.token, "b".repeat(40))).status).toBe(426);
      expect(await claimedJob(machine.token, registered)).toMatchObject({
        simulationId: "run-signed",
      });
    } finally {
      mocks.requireRelease = "";
    }
  });

  it("enrolls an admin's own machine already approved", async () => {
    await lend(admin, "rack-1");
    const { workers } = (await page(admin)).lent;
    expect(workers).toHaveLength(1);
    expect(workers[0]?.approved_at).not.toBeNull();
  });

  it("lists and removes only the machines an account lent", async () => {
    const machine = await lend(other, "laptop");
    const [lenderMachine] = (await page(lender)).lent.workers;
    expect((await page(other)).lent.workers.map((row) => row.worker_id)).toEqual([
      machine.worker_id,
    ]);

    expect(
      await actions.remove(form(other, { worker_id: lenderMachine?.worker_id ?? "" })),
    ).toMatchObject({ status: 404 });
    expect(await actions.remove(form(other, { worker_id: machine.worker_id }))).toEqual({
      removed: machine.worker_id,
    });
    expect(await statusOf(claim(machine.token))).toBe(401);
    expect((await page(lender)).lent.workers[0]?.revoked_at).toBeNull();
  });

  it("caps an account at three codes or machines awaiting approval, under concurrent requests", async () => {
    const pending = { id: "pending", email: "eva@example.com", emailVerified: true };
    await addUser(pending.id);
    const create = () => actions.create(form(pending, { institution: "Colegio Andino" }));

    const waiting = await lend(pending, "aula-9");
    const results = await Promise.all([create(), create(), create(), create()]);
    expect(results.filter((created) => "enrollment" in (created as object))).toHaveLength(2);
    expect(
      results.filter((created) => (created as { status?: number }).status === 429),
    ).toHaveLength(2);
    expect((await page(pending)).lent.open_enrollments).toHaveLength(2);

    await actions.remove(form(pending, { worker_id: waiting.worker_id }));
    expect(await create()).toHaveProperty("enrollment");
    expect(await create()).toMatchObject({ status: 429 });
  });
});
