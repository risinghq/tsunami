import { portArrivals, type PortArrival } from "./arrivals";

/**
 * A completed production run of the DHN report model, kept verbatim: a test
 * earthquake off Callao on 2026-10-16. The landing page replays it, so every
 * number it shows came out of the model.
 */
export const heroRun = {
  mw: 8.5,
  depthKm: 30,
  lat: -12.5,
  lon: -77.5,
  origin: "2026-10-16T12:00:00Z",
  travel: {
    distances: {
      Ilo: 873.515762648204,
      Arica: 1015.963587104313,
      Atico: 583.1578177801056,
      Paita: 914.841440855666,
      Pisco: 195.44983586646768,
      Callao: 60.07671131173839,
      Camana: 694.590435337621,
      Huacho: 153.76498376993737,
      Talara: 974.2651542890399,
      Huarmey: 279.46534546879167,
      "La Cruz": 1042.6946371999024,
      Chimbote: 399.613178702707,
      Matarani: 765.6983259367153,
      Pimentel: 683.908825629689,
      "San Juan": 405.65770200311505,
      Salaverry: 501.8962639291471,
      "Cerro Azul": 125.01069684020162,
    },
    arrival_times: {
      Ilo: "2026-10-16T13:18:00Z",
      Arica: "2026-10-16T13:29:00Z",
      Atico: "2026-10-16T13:02:00Z",
      Paita: "2026-10-16T13:21:00Z",
      Pisco: "2026-10-16T12:42:00Z",
      Callao: "2026-10-16T12:16:00Z",
      Camana: "2026-10-16T13:17:00Z",
      Huacho: "2026-10-16T12:50:00Z",
      Talara: "2026-10-16T13:25:00Z",
      Huarmey: "2026-10-16T13:08:00Z",
      "La Cruz": "2026-10-16T13:31:00Z",
      Chimbote: "2026-10-16T12:46:00Z",
      Matarani: "2026-10-16T13:10:00Z",
      Pimentel: "2026-10-16T13:10:00Z",
      "San Juan": "2026-10-16T13:10:00Z",
      Salaverry: "2026-10-16T12:56:00Z",
      "Cerro Azul": "2026-10-16T12:24:00Z",
    },
  },
} as const;

export const heroArrivals: PortArrival[] = portArrivals(heroRun.travel, heroRun.origin);

/** Set in sessionStorage once the replay has played, so it plays once per visit. */
export const heroRunSeenKey = "tsdhn:hero-run-seen";

/**
 * Runs in the document head, before the first paint. It marks the page when the
 * replay will play, so the server's finished frame is hidden instead of shown and
 * then rewound when the page hydrates. The whole tag lives here because a Svelte
 * file's linter reads a `<script>` in a template string as the component's own.
 */
export const heroRunGateTag = `<script>try{if(!sessionStorage.getItem(${JSON.stringify(heroRunSeenKey)})&&!matchMedia("(prefers-reduced-motion: reduce)").matches)document.documentElement.dataset.heroRun="pending"}catch(e){}</script>`;

export const heroStages = ["Ruptura", "Propagación", "Lista"] as const;

const RUPTURE_MS = 900;
const PROPAGATE_MS = 1800;
const ROW_START_MS = 2300;
const ROW_GAP_MS = 280;
const COUNT_MS = 450;
const FLASH_MS = 800;
/** Frames of the wave per second of travel; the ASCII art reads better stepped than smooth. */
const TRAVEL_STEPS = 20;

export interface RunRow {
  shown: boolean;
  /** How far the minutes have counted up, 0..1. */
  count: number;
  /** The count just landed: the number takes the accent for a moment. */
  flash: boolean;
}

export interface RunFrame {
  stage: 0 | 1 | 2;
  /** How far the wave has travelled toward the coast, 0..1, stepped. */
  travel: number;
  rows: RunRow[];
}

function clamp(value: number): number {
  return Math.min(1, Math.max(0, value));
}

/** The replay's length in milliseconds for `rowCount` rows: the last row lands and its flash fades. */
export function runLength(rowCount: number): number {
  return ROW_START_MS + Math.max(0, rowCount - 1) * ROW_GAP_MS + COUNT_MS + FLASH_MS;
}

/** What the replay shows `elapsed` milliseconds after it starts. */
export function runFrame(elapsed: number, rowCount: number): RunFrame {
  const rows = Array.from({ length: rowCount }, (_, index): RunRow => {
    const since = elapsed - (ROW_START_MS + index * ROW_GAP_MS);
    return {
      shown: since >= 0,
      count: clamp(since / COUNT_MS),
      flash: since >= COUNT_MS && since < COUNT_MS + FLASH_MS,
    };
  });
  const counted = rowCount === 0 || rows[rowCount - 1].count === 1;
  const stage = counted ? 2 : elapsed < RUPTURE_MS ? 0 : 1;
  const travel =
    Math.floor(clamp((elapsed - RUPTURE_MS) / PROPAGATE_MS) * TRAVEL_STEPS) / TRAVEL_STEPS;
  return { stage, travel, rows };
}

/** The frame the page rests on, and what the server renders. */
export function finalFrame(rowCount: number): RunFrame {
  return runFrame(runLength(rowCount), rowCount);
}
