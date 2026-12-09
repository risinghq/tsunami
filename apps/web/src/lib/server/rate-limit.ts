interface Window {
  start: number;
  count: number;
}

interface Options {
  limit: number;
  windowMs: number;
  now?: () => number;
}

/** Past this many tracked keys, each call first drops the windows that ended. */
const PRUNE_AT = 10_000;

/**
 * A fixed-window counter per key, held in this process. The web app runs as
 * one process, so the count is exact; a second replica would double the limit.
 */
export function createRateLimiter({ limit, windowMs, now = Date.now }: Options) {
  const windows = new Map<string, Window>();

  function prune(at: number): void {
    for (const [key, window] of windows) {
      if (at - window.start >= windowMs) windows.delete(key);
    }
  }

  /** Counts one call for `key` and says whether it stays within the limit. */
  return function allow(key: string): boolean {
    const at = now();
    if (windows.size >= PRUNE_AT) prune(at);
    const window = windows.get(key);
    if (!window || at - window.start >= windowMs) {
      windows.set(key, { start: at, count: 1 });
      return true;
    }
    window.count += 1;
    return window.count <= limit;
  };
}

/**
 * Visitors may ask for estimates without an account. Each edit of the form asks
 * once after a 400 ms pause, so 60 a minute covers steady typing.
 */
export const allowVisitorEstimate = createRateLimiter({ limit: 60, windowMs: 60_000 });

/** Three recovery mails an hour per address, so the form cannot flood someone's inbox. */
export const allowResetMail = createRateLimiter({ limit: 3, windowMs: 3_600_000 });
