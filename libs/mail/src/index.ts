import mjml2html from "mjml";

/** A rendered mail: the HTML part and a plain-text part written for reading, not stripped from the HTML. */
export interface MailContent {
  subject: string;
  html: string;
  text: string;
}

/** Colours and type from apps/web/src/lib/styles/tokens.css, light theme. Mail clients ignore CSS variables. */
const theme = {
  page: "#f9f9f9",
  card: "#ffffff",
  border: "#ededed",
  ink: "#262626",
  muted: "#737373",
  tide: "#0a6cb4",
  tideInk: "#0b62a3",
  font: "Inter, -apple-system, 'Segoe UI', Roboto, Helvetica, Arial, sans-serif",
};

const ESCAPES: Record<string, string> = {
  "&": "&amp;",
  "<": "&lt;",
  ">": "&gt;",
  '"': "&quot;",
  "'": "&#39;",
};

/** MJML passes text through to HTML, so every value a template did not write itself goes through this. */
export function escape(value: string): string {
  return value.replace(/[&<>"']/gu, (char) => ESCAPES[char] ?? char);
}

interface Layout {
  /** The line a mail client shows after the subject in the inbox. */
  preview: string;
  heading: string;
  /** Escaped HTML, one paragraph each. */
  before: string[];
  action: { label: string; url: string };
  after: string[];
}

function paragraph(html: string, color = theme.ink): string {
  return `<mj-text color="${color}" padding="0 0 16px 0">${html}</mj-text>`;
}

function layout(subject: string, body: Layout): string {
  return `<mjml lang="es">
  <mj-head>
    <mj-title>${escape(subject)}</mj-title>
    <mj-preview>${escape(body.preview)}</mj-preview>
    <mj-attributes>
      <mj-all font-family="${theme.font}" />
      <mj-text font-size="15px" line-height="24px" />
    </mj-attributes>
  </mj-head>
  <mj-body background-color="${theme.page}" width="560px">
    <mj-section padding="40px 33px 16px">
      <mj-column>
        <mj-text font-size="15px" font-weight="600" letter-spacing="-0.01em" color="${theme.ink}" padding="0">
          <span style="color:${theme.tide}">&#9632;</span>&nbsp;Tsunami
        </mj-text>
      </mj-column>
    </mj-section>
    <mj-section background-color="${theme.card}" border="1px solid ${theme.border}" border-radius="12px" padding="32px 32px 16px">
      <mj-column>
        <mj-text font-size="20px" line-height="28px" font-weight="600" letter-spacing="-0.02em" color="${theme.ink}" padding="0 0 16px 0">${escape(body.heading)}</mj-text>
        ${body.before.map((html) => paragraph(html)).join("\n        ")}
        <mj-button href="${escape(body.action.url)}" background-color="${theme.tide}" color="#ffffff" font-size="15px" font-weight="500" border-radius="8px" inner-padding="12px 20px" align="left" padding="8px 0 24px 0">${escape(body.action.label)}</mj-button>
        ${body.after.map((html) => paragraph(html, theme.muted)).join("\n        ")}
      </mj-column>
    </mj-section>
    <mj-section padding="16px 33px 40px">
      <mj-column>
        <mj-text font-size="13px" line-height="20px" color="${theme.muted}" padding="0">
          Un proyecto del equipo de investigación de <a href="https://rising.sh" style="color:${theme.tideInk}">rising.sh</a>.
        </mj-text>
      </mj-column>
    </mj-section>
  </mj-body>
</mjml>`;
}

async function render(source: string): Promise<string> {
  const { html } = await mjml2html(source, { validationLevel: "strict", keepComments: false });
  return html;
}

/** The recovery mail. The link is Better Auth's, which checks the token and then opens /reset-password. */
export async function renderResetMail(url: string): Promise<MailContent> {
  const subject = "Restablecer su contraseña de Tsunami";
  const html = await render(
    layout(subject, {
      preview: "El enlace vence en una hora.",
      heading: "Restablecer su contraseña",
      before: [
        "Recibimos un pedido para restablecer la contraseña de su cuenta de Tsunami. Para elegir una nueva, use este botón. El enlace vence en una hora.",
      ],
      action: { label: "Elegir una contraseña nueva", url },
      after: [
        `Si el botón no abre, copie este enlace en su navegador:<br /><a href="${escape(url)}" style="color:${theme.tideInk};word-break:break-all">${escape(url)}</a>`,
        "Si no lo pidió, ignore este correo. Su contraseña no cambia.",
      ],
    }),
  );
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
  return { subject, html, text };
}
