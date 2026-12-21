import { z } from "zod";

import { calculationSchema, travelTimesSchema } from "#lib/schema/compute.js";
import { isFinished } from "#lib/simulation-status.js";

const text = z.string().nullable().default(null);
const count = z.number().nullable().default(null);

/** A run's progress as its status route answers it. */
const jobFrameSchema = z.object({
  status: z.string(),
  details: text,
  jobs: z
    .array(
      z.object({
        kind: z.enum(["wave", "flood"]),
        status: z.string(),
        step: text,
        stepIndex: count,
        totalSteps: count,
        stepFraction: count,
      }),
    )
    .default([]),
  calculation: calculationSchema.nullable().default(null),
  travel_times: travelTimesSchema.nullable().default(null),
  error: text,
  outputs: z.array(z.string()).default([]),
});

export type JobFrame = z.infer<typeof jobFrameSchema>;

interface Handlers {
  onFrame: (frame: JobFrame) => void;
  /** A poll failed and the next one waits longer, or a poll answered again. */
  onReconnecting: (reconnecting: boolean) => void;
  /** The job reached a status that will not change. */
  onFinished: () => void;
  /** The polls kept failing: the session ended, the job is gone, or the site is down. */
  onGaveUp: () => void;
}

interface Timing {
  intervalMs: number;
  /** First wait after a failed poll; each failure in a row doubles it. */
  retryMs: number;
  maxRetryMs: number;
  /** Failed polls in a row before giving up. */
  maxRetries: number;
}

const TIMING: Timing = { intervalMs: 2000, retryMs: 5000, maxRetryMs: 60_000, maxRetries: 6 };

interface Options extends Partial<Timing> {
  fetch?: typeof fetch;
}

async function poll(url: string, get: typeof fetch): Promise<JobFrame | null> {
  try {
    const response = await get(url, { headers: { accept: "application/json" } });
    if (!response.ok) return null;
    const frame = jobFrameSchema.safeParse(await response.json());
    return frame.success ? frame.data : null;
  } catch {
    return null;
  }
}

/** Poll a job's status until it finishes; returns a function that stops. */
export function followJob(
  url: string,
  { onFrame, onReconnecting, onFinished, onGaveUp }: Handlers,
  { fetch: get = fetch, ...timing }: Options = {},
): () => void {
  const { intervalMs, retryMs, maxRetryMs, maxRetries } = { ...TIMING, ...timing };
  let timer: ReturnType<typeof setTimeout> | undefined;
  let stopped = false;
  let failures = 0;

  function failed() {
    if (failures >= maxRetries) {
      stopped = true;
      onReconnecting(false);
      onGaveUp();
      return;
    }
    if (failures === 0) onReconnecting(true);
    timer = setTimeout(() => void tick(), Math.min(retryMs * 2 ** failures++, maxRetryMs));
  }

  function received(frame: JobFrame) {
    if (failures > 0) onReconnecting(false);
    failures = 0;
    onFrame(frame);
    if (!isFinished(frame.status)) {
      timer = setTimeout(() => void tick(), intervalMs);
      return;
    }
    stopped = true;
    onFinished();
  }

  async function tick() {
    const frame = await poll(url, get);
    if (stopped) return;
    if (frame) received(frame);
    else failed();
  }

  timer = setTimeout(() => void tick(), intervalMs);
  return () => {
    stopped = true;
    clearTimeout(timer);
  };
}
