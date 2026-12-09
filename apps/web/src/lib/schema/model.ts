/**
 * The compute models a simulation can run on. "forecast" draws its grids on the
 * map in minutes; "legacy" is the DHN pipeline that writes PDF reports in about
 * 13 minutes on a free worker (docs/deploy.md, reference run).
 */
export const MODELS = ["forecast", "legacy"] as const;

export type Model = (typeof MODELS)[number];
