import { escape } from "./escape.js";
import { RESET_URL } from "./placeholder.js";
import resetHtml from "./reset.html?raw";

/** A rendered mail: the HTML part and a plain-text part written for reading, not stripped from the HTML. */
export interface MailContent {
  subject: string;
  html: string;
  text: string;
}

/** The recovery mail. The link is Better Auth's, which checks the token and then opens /reset-password. */
export function renderResetMail(url: string): MailContent {
  const text = [
    "Recibimos un pedido para restablecer la contraseña de su cuenta de Tsunami.",
    "",
    "Para elegir una nueva, abra este enlace. Vence en una hora:",
    url,
    "",
    "Si no lo pidió, ignore este correo. Su contraseña no cambia.",
    "",
    "Un proyecto del equipo de investigación de rising.sh",
  ].join("\n");
  return {
    subject: "Restablecer su contraseña de Tsunami",
    html: resetHtml.replaceAll(RESET_URL, () => escape(url)),
    text,
  };
}
