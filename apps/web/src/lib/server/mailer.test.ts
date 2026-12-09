import { afterEach, describe, expect, it, vi } from "vitest";

const mocks = vi.hoisted(() => ({ sendMail: vi.fn(), createTransport: vi.fn() }));
vi.mock("nodemailer", () => ({ createTransport: mocks.createTransport }));

const MAIL = { to: "ana@dhn.pe", subject: "Asunto", text: "Texto" };

function mailer(env: { SMTP_URL?: string; MAIL_FROM?: string }) {
  vi.resetModules();
  vi.doMock("$app/env/private", () => env);
  mocks.createTransport.mockReturnValue({ sendMail: mocks.sendMail });
  return import("./mailer");
}

afterEach(() => vi.clearAllMocks());

describe("mailer", () => {
  it("sends from MAIL_FROM through SMTP_URL", async () => {
    mocks.sendMail.mockResolvedValue({});
    const { mailConfigured, sendMail } = await mailer({
      SMTP_URL: "smtps://user:pass@smtp.example",
      MAIL_FROM: "Tsunami <no-reply@example>",
    });
    sendMail(MAIL);
    expect(mailConfigured).toBe(true);
    expect(mocks.createTransport).toHaveBeenCalledWith("smtps://user:pass@smtp.example");
    expect(mocks.sendMail).toHaveBeenCalledWith({ from: "Tsunami <no-reply@example>", ...MAIL });
  });

  it("logs a failed send instead of throwing", async () => {
    const log = vi.spyOn(console, "error").mockImplementation(() => {});
    mocks.sendMail.mockRejectedValue(new Error("refused"));
    const { sendMail } = await mailer({ SMTP_URL: "smtp://smtp.example", MAIL_FROM: "a@example" });
    sendMail(MAIL);
    await vi.waitFor(() => {
      expect(log).toHaveBeenCalledWith("mail: send failed", expect.any(Error));
    });
  });

  it("is off and sends nothing without settings", async () => {
    const log = vi.spyOn(console, "error").mockImplementation(() => {});
    const { mailConfigured, sendMail } = await mailer({
      SMTP_URL: undefined,
      MAIL_FROM: undefined,
    });
    sendMail(MAIL);
    expect(mailConfigured).toBe(false);
    expect(mocks.createTransport).not.toHaveBeenCalled();
    expect(log).toHaveBeenCalledOnce();
  });
});
