const BASE = "http://site.invalid";

/**
 * A same-site path from a `redirectTo` parameter, or the fallback. A user who
 * signs in with no destination lands in the app, not on the public site. Browsers
 * strip tab, CR and LF from URLs and read `\` as `/`, so "/\t/evil.example"
 * means another host; control characters and backslashes are refused.
 */
export function safeRedirectPath(
  value: string | null | undefined,
  fallback = "/simulations",
): string {
  if (value === null || value === undefined || !value.startsWith("/") || value.startsWith("//")) {
    return fallback;
  }
  if (/[\p{Cc}\\]/u.test(value)) return fallback;
  try {
    if (new URL(value, BASE).origin !== BASE) return fallback;
  } catch {
    return fallback;
  }
  return value;
}
