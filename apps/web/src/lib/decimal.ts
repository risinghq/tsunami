/**
 * A number as people type it: a decimal comma or point, spaces anywhere, and
 * for a coordinate a trailing hemisphere letter (S or W/O makes it negative).
 * Returns undefined for an empty field and NaN for text that is not a number,
 * so the schema can tell "missing" from "wrong".
 */
export function parseDecimal(text: string, { hemisphere = false } = {}): number | undefined {
  let clean = text.replace(/\s+/gu, "").replace(",", ".").toUpperCase();
  if (clean === "") return undefined;

  let sign = 1;
  const letter = hemisphere ? /^(.*?)[°º]?([NSEWO])$/u.exec(clean) : null;
  if (letter) {
    clean = letter[1] ?? "";
    if (clean.startsWith("-")) return Number.NaN;
    sign = letter[2] === "S" || letter[2] === "W" || letter[2] === "O" ? -1 : 1;
  }

  if (!/^[+-]?(\d+\.?\d*|\.\d+)$/u.test(clean)) return Number.NaN;
  return sign * Number(clean);
}

/** The text a field opens with for a stored number, empty for a missing one. */
export function decimalText(value: number | null | undefined): string {
  return typeof value === "number" && Number.isFinite(value) ? String(value) : "";
}
