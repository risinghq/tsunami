import { describe, expect, it } from "vitest";

import { formatLogTime, type HistoryEvent, historyOf } from "./run-history.js";

const at = (seconds: number) => new Date(Date.UTC(2026, 11, 21, 14, 0, seconds));

/** An event `minute` minutes in. */
function event(
  minute: number,
  facts: Partial<HistoryEvent> & Pick<HistoryEvent, "kind">,
): HistoryEvent {
  return {
    id: minute,
    attempt: 1,
    worker_name: "zeus",
    revision: "2258220abcdef",
    step: null,
    error_type: null,
    message: null,
    traceback: null,
    created_at: at(minute * 60),
    ...facts,
  };
}

describe("a job's history", () => {
  it("shows who ran each attempt, how long each step took and where it broke", () => {
    const entries = historyOf(
      [
        event(0, { kind: "claimed" }),
        event(1, { kind: "step", step: "propagation" }),
        event(4, {
          kind: "retried",
          step: "propagation",
          error_type: "MemoryError",
          message: "out of memory",
          traceback: "Traceback",
        }),
        event(5, { kind: "claimed", attempt: 2, revision: null }),
      ],
      at(7 * 60),
    );

    expect(entries.map(({ label, detail, spent }) => [label, detail, spent])).toEqual([
      ["Un equipo la tomó", "Intento 1 · zeus · código 2258220", "1 min"],
      ["Propagación del tsunami", null, "3 min"],
      ["Falló y se vuelve a intentar", "En el paso: Propagación del tsunami", null],
      ["Un equipo la tomó", "Intento 2 · zeus", "lleva 2 min"],
    ]);
    expect(entries[2]).toMatchObject({
      error: "MemoryError: out of memory",
      traceback: "Traceback",
      tone: "danger",
    });
    expect(entries[1]).toMatchObject({ error: null, tone: "neutral" });
  });

  it("gives the time in Peru, to the second", () => {
    expect(formatLogTime(at(7))).toMatch(/21.*dic.*09:00:07/u);
  });
});
