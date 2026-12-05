import { z } from "zod";

import { calculationSchema, travelTimesSchema } from "#lib/schema/compute.js";
import { isFinished } from "#lib/simulation-status.js";

const text = z.string().nullable().default(null);
const count = z.number().nullable().default(null);

/** The progress stream's frame; field names follow the compute API. */
const jobFrameSchema = z.object({
  status: z.string(),
  details: text,
  step: text,
  step_index: count,
  total_steps: count,
  calculation: calculationSchema.nullable().default(null),
  travel_times: travelTimesSchema.nullable().default(null),
  error: text,
  outputs: z.array(z.string()).default([]),
});

export type JobFrame = z.infer<typeof jobFrameSchema>;

/** A frame from the stream's data, or null for data that is not a job frame. */
export function parseFrame(data: unknown): JobFrame | null {
  if (typeof data !== "string") return null;
  try {
    const frame = jobFrameSchema.safeParse(JSON.parse(data));
    return frame.success ? frame.data : null;
  } catch {
    return null;
  }
}

interface Handlers {
  onFrame: (frame: JobFrame) => void;
  /** The stream dropped and is being reopened, or is back. */
  onReconnecting: (reconnecting: boolean) => void;
  /** The job reached a status that will not change. */
  onFinished: () => void;
  /** The stream cannot be reopened: the session ended, the job is gone, or the service stays down. */
  onGaveUp: () => void;
}

interface Retry {
  /** First wait before reopening; each failure doubles it. */
  retryMs: number;
  maxRetryMs: number;
  /** Consecutive failed reopenings before giving up. */
  maxRetries: number;
}

const RETRY: Retry = { retryMs: 5000, maxRetryMs: 60_000, maxRetries: 6 };

interface Options extends Partial<Retry> {
  EventSource?: typeof EventSource;
}

/** The wait before reopening after `failures` failed reopenings, or null to give up. */
function retryDelay(failures: number, { retryMs, maxRetryMs, maxRetries }: Retry): number | null {
  return failures >= maxRetries ? null : Math.min(retryMs * 2 ** failures, maxRetryMs);
}

/**
 * Follow a job's progress until it finishes; returns a function that stops.
 * The browser reopens a stream the relay ended. One it gave up on is reopened
 * here with a growing wait, because a refused connection, an expired session
 * and a missing job look the same. After `maxRetries` failures in a row it
 * calls `onGaveUp`.
 */
export function followJob(
  url: string,
  { onFrame, onReconnecting, onFinished, onGaveUp }: Handlers,
  { EventSource: Source = EventSource, ...retry }: Options = {},
): () => void {
  const backoff = { ...RETRY, ...retry };
  let source: EventSource | undefined;
  let retryTimer: ReturnType<typeof setTimeout> | undefined;
  let stopped = false;
  let failures = 0;

  function open() {
    const current = new Source(url);
    source = current;
    current.onopen = () => {
      failures = 0;
      onReconnecting(false);
    };
    current.onmessage = (event: MessageEvent<unknown>) => {
      const frame = parseFrame(event.data);
      if (frame === null) return;
      onFrame(frame);
      if (isFinished(frame.status)) {
        stopped = true;
        current.close();
        onFinished();
      }
    };
    current.onerror = () => {
      if (stopped) return;
      onReconnecting(true);
      if (current.readyState !== Source.CLOSED) return;
      const delay = retryDelay(failures++, backoff);
      if (delay !== null) {
        retryTimer = setTimeout(open, delay);
        return;
      }
      stopped = true;
      onReconnecting(false);
      onGaveUp();
    };
  }

  open();
  return () => {
    stopped = true;
    source?.close();
    clearTimeout(retryTimer);
  };
}
