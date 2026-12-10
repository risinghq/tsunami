import { afterEach, describe, expect, it, vi } from "vitest";

const mocks = vi.hoisted(() => ({ sendMail: vi.fn(), createTransport: vi.fn() }));
vi.mock("nodemailer", () => ({ createTransport: mocks.createTransport }));

const TO = "ana@dhn.pe";
const MAIL = { subject: "Asunto", html: "<p>Texto</p>", text: "Texto" };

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
    sendMail(TO, Promise.resolve(MAIL));
    expect(mailConfigured).toBe(true);
    expect(mocks.createTransport).toHaveBeenCalledWith("smtps://user:pass@smtp.example");
    await vi.waitFor(() => {
      expect(mocks.sendMail).toHaveBeenCalledWith({
        from: "Tsunami <no-reply@example>",
        to: TO,
        ...MAIL,
      });
    });
  });

  it.each([
    [
      "the send",
      () => Promise.resolve(MAIL),
      () => mocks.sendMail.mockRejectedValue(new Error("refused")),
    ],
    ["the render", () => Promise.reject(new Error("bad template")), () => {}],
  ])("logs a failed %s instead of throwing", async (_, content, arrange) => {
    const log = vi.spyOn(console, "error").mockImplementation(() => {});
    arrange();
    const { sendMail } = await mailer({ SMTP_URL: "smtp://smtp.example", MAIL_FROM: "a@example" });
    sendMail(TO, content());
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
    sendMail(TO, Promise.resolve(MAIL));
    expect(mailConfigured).toBe(false);
    expect(mocks.createTransport).not.toHaveBeenCalled();
    expect(log).toHaveBeenCalledOnce();
  });
});
