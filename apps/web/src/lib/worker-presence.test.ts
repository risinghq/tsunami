import { describe, expect, it } from "vitest";

import { presence, presenceTone, type WorkerSignals } from "./worker-presence.js";

const NOW = new Date("2026-12-07T12:00:00Z");
const EARLIER = "2026-12-07T11:55:00Z";

const signals = (changes: Partial<WorkerSignals>): WorkerSignals => ({
  approved_at: EARLIER,
  last_seen_at: null,
  revoked_at: null,
  online: false,
  ...changes,
});

describe("worker presence", () => {
  it.each([
    ["revoked", { revoked_at: EARLIER, last_seen_at: EARLIER }, "off", /^Sin acceso desde .+/u],
    [
      "revoked before approval",
      { revoked_at: EARLIER, approved_at: null },
      "off",
      /^Sin acceso desde .+/u,
    ],
    [
      "unapproved, though it sends signals",
      { approved_at: null, online: true },
      "pending",
      /^Pendiente de aprobación$/u,
    ],
    ["online", { online: true, last_seen_at: EARLIER }, "online", /^En línea$/u],
    ["silent", { last_seen_at: EARLIER }, "off", /^Última señal .+/u],
    ["never connected", {}, "off", /^Aún no se conecta$/u],
  ] as const)("describes a worker that is %s", (_, changes, tone, text) => {
    const worker = signals(changes);
    expect(presenceTone(worker)).toBe(tone);
    expect(presence(worker, NOW)).toMatch(text);
  });
});
