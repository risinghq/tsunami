/**
 * Who may open a run: its owner only, anyone with its link, or anyone, with the run listed in the
 * gallery. Only a completed run is shared.
 */
export const VISIBILITIES = ["private", "unlisted", "public"] as const;

export type Visibility = (typeof VISIBILITIES)[number];

export function isVisibility(value: unknown): value is Visibility {
  return VISIBILITIES.some((visibility) => visibility === value);
}
