/**
 * Renders the mail template to `src/reset.html`. MJML is too large for the
 * Worker, so the app ships the rendered file. `--check` fails when the file is
 * not what the template renders.
 */
import { readFile, writeFile } from "node:fs/promises";

import { resetTemplate } from "../src/template.js";

const target = new URL("../src/reset.html", import.meta.url);
const html = `${(await resetTemplate()).trim()}\n`;

if (!process.argv.includes("--check")) {
  await writeFile(target, html);
} else if (html !== (await readFile(target, "utf8"))) {
  console.error("libs/mail/src/reset.html is out of date; run `bun run --cwd libs/mail render`");
  process.exit(1);
}
