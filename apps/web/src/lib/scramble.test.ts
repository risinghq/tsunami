import { describe, expect, it } from "vitest";

import { scrambleFrame } from "./scramble";

describe("scrambleFrame", () => {
  const text = "Propagación del tsunami";

  it("prints the text once resolved and noise of the same length before", () => {
    expect(scrambleFrame(text, 1, 3)).toBe(text);
    const noise = scrambleFrame(text, 0, 3);
    expect(noise).toHaveLength(text.length);
    expect(noise).not.toBe(text);
  });

  it("keeps spaces so the words hold their shape", () => {
    const noise = scrambleFrame(text, 0, 7);
    const spaces = (line: string) => Array.from(line, (char) => char === " ");
    expect(spaces(noise)).toEqual(spaces(text));
  });

  it("resolves from the start and repeats the same frame for the same seed", () => {
    const half = scrambleFrame(text, 0.5, 2);
    expect(half.startsWith(text.slice(0, Math.floor(text.length / 2)))).toBe(true);
    expect(scrambleFrame(text, 0.5, 2)).toBe(half);
  });
});
