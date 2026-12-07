import { grain } from "./ascii";

const NOISE = "abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789*=?!";

/**
 * `text` part-way through resolving out of noise: the first `progress` of its
 * characters are final, the rest are noise. Spaces stay spaces so the words
 * keep their shape. The same `seed` and `progress` print the same frame.
 */
export function scrambleFrame(text: string, progress: number, seed: number): string {
  const resolved = Math.floor(Math.min(1, Math.max(0, progress)) * text.length);
  let frame = text.slice(0, resolved);
  for (let index = resolved; index < text.length; index += 1) {
    const char = text[index];
    frame +=
      char === " " ? " " : NOISE[Math.floor(grain(index, seed) * NOISE.length) % NOISE.length];
  }
  return frame;
}
