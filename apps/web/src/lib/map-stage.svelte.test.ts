import type { Snippet } from "svelte";
import { expect, it } from "vitest";

import { MapStage, type StageContent } from "./map-stage.svelte";

const panel = (() => {}) as unknown as Snippet;

function content(lat: number): StageContent {
  return {
    view: { lat, lon: -77, faultCorners: null, interactive: false, zoom: 5 },
    left: panel,
    right: null,
  };
}

it("keeps the next page's content when the page before it withdraws", () => {
  const stage = new MapStage();
  const first = content(-12);
  const second = content(-13);

  const releaseFirst = stage.show(first);
  // SvelteKit mounts the next page before it destroys the one it leaves.
  const releaseSecond = stage.show(second);
  releaseFirst();
  expect(stage.content).toBe(second);

  releaseSecond();
  expect(stage.content).toBeNull();
});
