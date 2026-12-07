import { isHttpError } from "@sveltejs/kit";
import { beforeEach, describe, expect, it, vi } from "vitest";

import { computeClient } from "#lib/server/compute-api.js";

import { actions as adminActions, load as adminLoad } from "./+page.server";

// The real module reads private environment variables from SvelteKit.
vi.mock("#lib/server/compute-api.js", () => ({ computeClient: vi.fn() }));
vi.mock("$app/env/private", () => ({ ADMIN_EMAILS: "ops@example.com" }));

async function expectHttpError(action: unknown, status: number) {
  try {
    await action;
    throw new Error("expected an HTTP error");
  } catch (caught) {
    expect(isHttpError(caught)).toBe(true);
    if (isHttpError(caught)) expect(caught.status).toBe(status);
  }
}

describe("admin page", () => {
  beforeEach(() => vi.resetAllMocks());

  const admin = { id: "user-1", email: "ops@example.com", emailVerified: true };
  const adminContext = (user: object) => ({ locals: { user }, fetch }) as never;

  it("answers not found to a user who is not an admin, without calling the compute service", async () => {
    await expectHttpError(adminLoad(adminContext({ ...admin, email: "ana@example.com" })), 404);
    await expectHttpError(adminLoad(adminContext({ ...admin, emailVerified: false })), 404);

    expect(computeClient).not.toHaveBeenCalled();
  });

  it("gives an admin the compute service's overview", async () => {
    const overview = { workers: [], queue: { queued: 0 }, recent_jobs: [] };
    const GET = vi.fn().mockResolvedValue({ data: overview, response: new Response() });
    vi.mocked(computeClient).mockReturnValue({ GET } as never);

    const result = await adminLoad(adminContext(admin));

    expect(GET).toHaveBeenCalledWith("/api/v1/admin/overview");
    expect(result).toMatchObject({ overview });
  });

  it("answers 502 when the compute service does not answer", async () => {
    const GET = vi
      .fn()
      .mockResolvedValue({ data: undefined, response: new Response(null, { status: 503 }) });
    vi.mocked(computeClient).mockReturnValue({ GET } as never);

    await expectHttpError(adminLoad(adminContext(admin)), 502);
  });

  const formContext = (user: object, fields: Record<string, string>) => {
    const body = new FormData();
    for (const [name, value] of Object.entries(fields)) body.set(name, value);
    const request = new Request("https://web.example/admin", { method: "POST", body });
    return { locals: { user }, fetch, request } as never;
  };

  it("issues an enrollment code for the institution an admin names", async () => {
    const enrollment = { code: "tse_x", institution: "IGP", expires_at: "2026-12-14T00:00:00Z" };
    const POST = vi.fn().mockResolvedValue({ data: enrollment, response: new Response() });
    vi.mocked(computeClient).mockReturnValue({ POST } as never);

    const result = await adminActions.enroll(formContext(admin, { institution: "  IGP " }));

    expect(POST).toHaveBeenCalledWith("/api/v1/admin/enrollments", {
      body: { institution: "IGP" },
    });
    expect(result).toEqual({ enrollment });
  });

  it.each(["   ", "x".repeat(81)])(
    "keeps the institution %j from the compute service",
    async (institution) => {
      const POST = vi.fn();
      vi.mocked(computeClient).mockReturnValue({ POST } as never);

      const result = await adminActions.enroll(formContext(admin, { institution }));

      expect(result).toMatchObject({ status: 400 });
      expect(POST).not.toHaveBeenCalled();
    },
  );

  it("revokes a worker for an admin and refuses anyone else", async () => {
    const POST = vi.fn().mockResolvedValue({ response: new Response(null, { status: 204 }) });
    vi.mocked(computeClient).mockReturnValue({ POST } as never);
    const fields = { worker_id: "worker-1" };

    await expectHttpError(
      adminActions.revoke(formContext({ ...admin, email: "ana@example.com" }, fields)),
      404,
    );
    expect(POST).not.toHaveBeenCalled();

    expect(await adminActions.revoke(formContext(admin, fields))).toEqual({ revoked: "worker-1" });
    expect(POST).toHaveBeenCalledWith("/api/v1/admin/remote-workers/{worker_id}/revoke", {
      params: { path: { worker_id: "worker-1" } },
    });
  });
});
