import { beforeEach, describe, expect, it, vi } from "vitest";

const mocks = vi.hoisted(() => ({ send: vi.fn(), waitUntil: vi.fn() }));
vi.mock("cloudflare:workers", () => ({
  env: { EMAIL: { send: mocks.send } },
  waitUntil: mocks.waitUntil,
}));

import { sendMail } from "./mailer";

const TO = "ana@dhn.pe";
const MAIL = { subject: "Asunto", html: "<p>Texto</p>", text: "Texto" };

beforeEach(() => vi.resetAllMocks());

describe("mailer", () => {
  it("sends from the project's address and keeps the Worker alive until it is sent", () => {
    mocks.send.mockResolvedValue({ messageId: "m1" });
    sendMail(TO, MAIL);
    expect(mocks.send).toHaveBeenCalledWith({
      from: { email: "no-reply@rising.sh", name: "Tsunami" },
      to: TO,
      ...MAIL,
    });
    expect(mocks.waitUntil).toHaveBeenCalledWith(expect.any(Promise));
  });

  it("logs a failed send instead of throwing", async () => {
    const log = vi.spyOn(console, "error").mockImplementation(() => {});
    mocks.send.mockRejectedValue(new Error("refused"));
    sendMail(TO, MAIL);
    await expect(mocks.waitUntil.mock.calls[0][0]).resolves.toBeUndefined();
    expect(log).toHaveBeenCalledWith("mail: send failed", expect.any(Error));
  });
});
