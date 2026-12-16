import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { followJob } from "./job-progress";

/**
 * Each poll takes the next answer: a status to report, or `refused` or `garbage` for a failure.
 * `times` holds the fake clock at each poll.
 */
function follow(answers: string[], timing = {}) {
  const events: string[] = [];
  const urls: string[] = [];
  const times: number[] = [];
  const start = Date.now();
  const fetch = vi.fn((url: string) => {
    urls.push(url);
    times.push(Date.now() - start);
    const answer = answers.shift() ?? "refused";
    if (answer === "refused") return Promise.reject(new TypeError("network"));
    const body = answer === "garbage" ? { nope: 1 } : { status: answer, outputs: [] };
    return Promise.resolve(Response.json(body));
  });
  const record = (event: string) => {
    events.push(event);
  };
  const stop = followJob(
    "/simulations/abc/status",
    {
      onFrame: (frame) => {
        record(`frame:${frame.status}`);
      },
      onReconnecting: (value) => {
        record(`reconnecting:${value}`);
      },
      onFinished: () => {
        record("finished");
      },
      onGaveUp: () => {
        record("gave up");
      },
    },
    {
      fetch: fetch as never,
      intervalMs: 2000,
      retryMs: 5000,
      maxRetryMs: 60_000,
      maxRetries: 3,
      ...timing,
    },
  );
  return { events, urls, times, stop };
}

beforeEach(() => vi.useFakeTimers());
afterEach(() => vi.useRealTimers());

describe("following a job", () => {
  it("polls every two seconds and stops when the job finishes", async () => {
    const { events, urls } = follow(["queued", "running", "completed"]);

    await vi.advanceTimersByTimeAsync(1999);
    expect(urls).toHaveLength(0);
    await vi.advanceTimersByTimeAsync(60_000);

    expect(events).toEqual(["frame:queued", "frame:running", "frame:completed", "finished"]);
    expect(urls).toEqual(Array(3).fill("/simulations/abc/status"));
  });

  it.each([
    ["a refused poll", "refused"],
    ["an answer that is not a job", "garbage"],
  ] as const)("waits longer after %s and says so until a poll answers", async (_, failure) => {
    const { events, urls } = follow([failure, "running"]);

    await vi.advanceTimersByTimeAsync(2000);
    expect(events).toEqual(["reconnecting:true"]);
    await vi.advanceTimersByTimeAsync(4999);
    expect(urls).toHaveLength(1);
    await vi.advanceTimersByTimeAsync(1);

    expect(urls).toHaveLength(2);
    expect(events).toEqual(["reconnecting:true", "reconnecting:false", "frame:running"]);
  });

  it("doubles the wait, caps it, and gives up after the last allowed retry", async () => {
    const { events, times } = follow([], { maxRetryMs: 8000 });

    await vi.advanceTimersByTimeAsync(10 * 60_000);

    // Polls at 2 s, then after waits of 5 s, 8 s and 8 s.
    expect(times).toEqual([2000, 7000, 15_000, 23_000]);
    expect(events).toEqual(["reconnecting:true", "reconnecting:false", "gave up"]);
  });

  it("counts only failures in a row", async () => {
    const { events } = follow([
      "refused",
      "running",
      "refused",
      "running",
      "refused",
      "running",
      "refused",
      "completed",
    ]);

    await vi.advanceTimersByTimeAsync(10 * 60_000);

    expect(events).not.toContain("gave up");
    expect(events.at(-1)).toBe("finished");
  });

  it("does not poll after it is stopped", async () => {
    const { urls, stop } = follow(["running", "running"]);

    await vi.advanceTimersByTimeAsync(2000);
    stop();
    await vi.advanceTimersByTimeAsync(60_000);

    expect(urls).toHaveLength(1);
  });
});
