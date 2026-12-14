import { afterAll, describe, expect, it, vi } from "vitest";

import { openTestDatabase } from "../../../test/d1.ts";

vi.mock("cloudflare:workers", () => ({ env: {} }));

import { allowResetMail } from "./rate-limit";

const { db, close } = await openTestDatabase();
afterAll(close);

describe("recovery mail limit", () => {
  it("allows three mails an hour to an address and refuses the fourth", async () => {
    const start = Date.parse("2026-12-14T12:00:00Z");
    const ask = (email: string, minutes: number) =>
      allowResetMail(db, email, new Date(start + minutes * 60_000));

    const atOnce = await Promise.all([0, 0, 0, 0].map((minutes) => ask("a@b.pe", minutes)));
    expect(atOnce.filter(Boolean)).toHaveLength(3);
    expect(await ask("c@d.pe", 0)).toBe(true);

    expect(await ask("a@b.pe", 59)).toBe(false);
    expect(await ask("a@b.pe", 60)).toBe(true);
  });
});
