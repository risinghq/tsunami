import { createContext, type Snippet } from "svelte";

import type { Corner, GridImage } from "#lib/forecast-grid.js";

export interface MapPoint extends Corner {
  name?: string;
  /** A point the user added, drawn apart from the stations. */
  own?: boolean;
}

/** What the shared map draws for the page on screen. */
export interface StageView {
  /** Null while the form holds no valid coordinate. */
  lat: number | null;
  lon: number | null;
  faultCorners: Corner[] | null;
  grid?: GridImage | null;
  extent?: GridImage["corners"] | null;
  points?: readonly MapPoint[];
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
  /**
   * The page's title and its answer. They open the left panel on a wide screen. On a phone they
   * stand above the map, and the right card follows the map.
   */
  head?: Snippet;
  /** The panel at the map's left on a wide screen, below the map on a phone. */
  left: Snippet;
  /** The card at the map's top right, or null for none. */
  readonly right: Snippet | null;
}

/**
 * One map and its panel frames, owned by the layout and kept across the pages under it. A page
 * fills them with `show`, so moving between pages changes content and not the frame.
 */
export class MapStage {
  content = $state.raw<StageContent | null>(null);

  // The incoming page shows its content before or after the outgoing page withdraws its own, and
  // a read of `content` in that teardown can still see the outgoing value while Svelte batches
  // the write. A plain list decides the winner without reading reactive state.
  #shown: StageContent[] = [];

  /** Shows a page's content and returns the call that withdraws it. */
  show(content: StageContent): () => void {
    this.#shown.push(content);
    this.content = content;
    return () => {
      this.#shown = this.#shown.filter((shown) => shown !== content);
      this.content = this.#shown.at(-1) ?? null;
    };
  }
}

export const [getMapStage, setMapStage] = createContext<MapStage>();
