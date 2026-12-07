import { describe, expect, it } from "vitest";
import { z } from "zod";

import { createRemoteWorkersPreview } from "./remote-workers.js";

const listSchema = z.object({
  workers: z.array(z.object({ worker_id: z.string(), revoked_at: z.string().nullish() })),
  open_enrollments: z.array(z.object({ institution: z.string() })),
});

describe("preview remote workers", () => {
  let clock = new Date("2026-12-07T12:00:00Z");
  const preview = createRemoteWorkersPreview(() => clock);
  const call = (path: string, init: RequestInit = {}) => {
    const response = preview.route(path, new Request(`http://stub.test${path}`, init));
    if (response === undefined) throw new Error(`no route for ${path}`);
    return response;
  };
  const list = async () =>
    listSchema.parse(await (await call("/api/v1/admin/remote-workers")).json());

  it("lists an issued code until it expires", async () => {
    const issued = await call("/api/v1/admin/enrollments", {
      method: "POST",
      body: JSON.stringify({ institution: "IGP" }),
    });
    expect(issued.status).toBe(201);
    expect((await list()).open_enrollments.map((code) => code.institution)).toEqual(["IGP"]);

    clock = new Date("2026-12-15T12:00:00Z");
    expect((await list()).open_enrollments).toEqual([]);
  });

  it("revokes a worker once and answers not found for an unknown one", async () => {
    const [worker] = (await list()).workers;
    const revoke = `/api/v1/admin/remote-workers/${worker.worker_id}/revoke`;

    expect((await call(revoke, { method: "POST" })).status).toBe(204);
    const revokedAt = (await list()).workers[0].revoked_at;
    clock = new Date("2026-12-16T12:00:00Z");
    expect((await call(revoke, { method: "POST" })).status).toBe(204);

    expect(revokedAt).toBe("2026-12-15T12:00:00.000Z");
    expect((await list()).workers[0].revoked_at).toBe(revokedAt);
    const unknown = "/api/v1/admin/remote-workers/nobody/revoke";
    expect((await call(unknown, { method: "POST" })).status).toBe(404);
  });

  it("leaves other paths to the rest of the stub", () => {
    expect(
      preview.route("/api/v1/admin/overview", new Request("http://stub.test")),
    ).toBeUndefined();
  });
});
