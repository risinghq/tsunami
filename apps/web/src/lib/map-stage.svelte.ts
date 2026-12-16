import { createContext, type Snippet } from "svelte";

import type { Corner, GridImage } from "#lib/forecast-grid.js";

/** What the shared map draws for the page on screen. */
export interface StageView {
  /** Null while the form holds no valid coordinate. */
  lat: number | null;
  lon: number | null;
  faultCorners: Corner[] | null;
  grid?: GridImage | null;
  extent?: GridImage["corners"] | null;
  points?: Corner[];
  interactive: boolean;
  zoom: number;
  onplace?: (point: Corner) => void;
  onpointer?: (point: Corner | null) => void;
}

/**
 * A page's part of the stage. `view` and `right` are read through getters, so the layout follows
 * the page's state.
 */
export interface StageContent {
  readonly view: StageView;
  /** The panel at the map's left on a wide screen, first below it on a phone. */
  left: Snippet;
  /** The card at the map's top right, or null for none. */
  readonly right: Snippet | null;
  /** On a phone, the right card comes before the left panel. */
  rightFirst?: boolean;
}

/**
 * One map and its panel frames, owned by the layout and kept across the pages under it. A page
 * fills them with `show`, so moving between pages changes content and not the frame.
 */
export class MapStage {
  content = $state.raw<StageContent | null>(null);

  /** Shows a page's content and returns the call that withdraws it. */
  show(content: StageContent): () => void {
    this.content = content;
    return () => {
      if (this.content === content) this.content = null;
    };
  }
}

export const [getMapStage, setMapStage] = createContext<MapStage>();
