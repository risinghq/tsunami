import type { components } from "@tsdhn/api-client";

import type { EarthquakeInput } from "#lib/schema/earthquake.js";
import type { Model } from "#lib/schema/model.js";
import type { StoredOutput } from "#lib/server/db/compute.js";

import { forecastFiles } from "./forecast-files.js";
import { haversineKm, PORTS, WAVE_KM_PER_HOUR } from "./ports.js";

type Calculation = components["schemas"]["CalculationResponse"];
type TravelTimes = components["schemas"]["TsunamiTravelResponse"];

export const DEMO_USER = {
  id: "preview-user",
  name: "Demo",
  email: "demo@tsdhn.test",
  password: "demo-preview",
};

/** The steps the real worker reports for each model, in order. */
export const STEPS: Record<Model, readonly string[]> = {
  legacy: [
    "fault_plane",
    "uplift",
    "propagation",
    "max_height_map",
    "mareogram",
    "arrival_times",
    "arrival_map",
  ],
  forecast: ["forecast"],
};

export interface CannedFile {
  filename: string;
  content_type: string;
  body: string | Uint8Array<ArrayBuffer>;
}

const COMMON = ["input", "runtime", "calculation", "travel_times_json", "travel_times_csv"];
const MAPS = ["max_height_map", "arrival_time_map", "mareogram"];

const OUTPUTS: Record<string, CannedFile> = {
  input: { filename: "input.json", content_type: "application/json", body: '{"preview":true}\n' },
  runtime: {
    filename: "runtime.json",
    content_type: "application/json",
    body: '{"engine":"preview stub"}\n',
  },
  calculation: {
    filename: "calculation.json",
    content_type: "application/json",
    body: '{"preview":true}\n',
  },
  travel_times_json: {
    filename: "travel_times.json",
    content_type: "application/json",
    body: '{"preview":true}\n',
  },
  travel_times_csv: {
    filename: "travel_times.csv",
    content_type: "text/csv",
    body: "port,minutes\nPreview,0\n",
  },
  max_height_map: {
    filename: "maxola.pdf",
    content_type: "application/pdf",
    body: minimalPdf("Mapa de altura máxima (vista previa)"),
  },
  arrival_time_map: {
    filename: "ttt.pdf",
    content_type: "application/pdf",
    body: minimalPdf("Mapa de tiempos de arribo (vista previa)"),
  },
  mareogram: {
    filename: "mareograma.svg",
    content_type: "image/svg+xml",
    body: '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 200 80"><polyline fill="none" stroke="#e5602b" stroke-width="2" points="0,40 30,40 50,10 70,70 90,25 110,55 130,35 160,42 200,40"/></svg>',
  },
};

/** The files a finished job of this model and input leaves, by output name. */
export function filesFor(model: Model, input: EarthquakeInput): Record<string, CannedFile> {
  const common = Object.fromEntries(COMMON.map((name) => [name, OUTPUTS[name]]));
  const forecast = forecastFiles(input);
  if (model === "forecast") return { ...common, ...forecast };
  // A DHN run draws the same map grids and keeps no station records or tides.
  const { station_records: _records, tides: _tides, ...grids } = forecast;
  return { ...common, ...grids, ...Object.fromEntries(MAPS.map((name) => [name, OUTPUTS[name]])) };
}

/** The outputs the job row keeps in its `documents` column, as the engine's catalogue marks them. */
const DOCUMENTS = new Set([
  "input",
  "runtime",
  "max_height_grid_header",
  "arrival_time_grid_header",
  "surface_frames_header",
  "station_records",
  "tides",
]);
/** The outputs the job row keeps in its `calculation` and `travel_times` columns. */
const RESULTS = new Set(["calculation", "travel_times_json"]);

export function storedOutputs(model: Model, input: EarthquakeInput): StoredOutput[] {
  return Object.entries(filesFor(model, input)).map(([name, output]) => ({
    name,
    ...(DOCUMENTS.has(name) || RESULTS.has(name) ? {} : { key: `preview/${name}` }),
    filename: output.filename,
    content_type: output.content_type,
  }));
}

/** The `documents` column of a finished job of this model and input. */
export function documentsFor(model: Model, input: EarthquakeInput): Record<string, unknown> {
  return Object.fromEntries(
    Object.entries(filesFor(model, input))
      .filter(([name]) => DOCUMENTS.has(name))
      .map(([name, output]): [string, unknown] => [
        name,
        JSON.parse(Buffer.from(output.body).toString()),
      ]),
  );
}

function minimalPdf(text: string): string {
  const ascii = text.normalize("NFD").replace(/[^\x20-\x7e]/gu, "");
  const stream = `BT /F1 18 Tf 40 100 Td (${ascii}) Tj ET`;
  const objects = [
    "<< /Type /Catalog /Pages 2 0 R >>",
    "<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
    "<< /Type /Page /Parent 2 0 R /MediaBox [0 0 360 200] /Contents 4 0 R /Resources << /Font << /F1 5 0 R >> >> >>",
    `<< /Length ${stream.length} >>\nstream\n${stream}\nendstream`,
    "<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>",
  ];
  let body = "%PDF-1.4\n";
  const offsets: number[] = [];
  objects.forEach((object, index) => {
    offsets.push(body.length);
    body += `${index + 1} 0 obj\n${object}\nendobj\n`;
  });
  const xref = body.length;
  body += `xref\n0 ${objects.length + 1}\n0000000000 65535 f \n`;
  for (const offset of offsets) body += `${String(offset).padStart(10, "0")} 00000 n \n`;
  body += `trailer\n<< /Size ${objects.length + 1} /Root 1 0 R >>\nstartxref\n${xref}\n%%EOF\n`;
  return body;
}

const KM_PER_DEGREE = 111.2;

function warningFor(magnitude: number, depth: number): string {
  if (depth > 60 || magnitude < 7) return "El epicentro está en el mar y NO genera tsunami";
  if (magnitude >= 8.8) return "Genera un tsunami grande y destructivo";
  if (magnitude >= 8.3995) return "Genera un tsunami potencialmente destructivo";
  if (magnitude >= 7.9) return "Genera un tsunami pequeño";
  return "Probable tsunami pequeño y local";
}

/** The source parameters for an earthquake, from Wells and Coppersmith scaling. */
export function calculationFor(input: EarthquakeInput): Calculation {
  const length = 10 ** (-2.44 + 0.59 * input.Mw);
  const width = 10 ** (-1.01 + 0.32 * input.Mw);
  const moment = 10 ** (1.5 * input.Mw + 9.1);
  const dislocation = moment / (3e10 * length * 1e3 * width * 1e3);
  const azimuth = 340;
  const dip = 18;

  const strike = (azimuth * Math.PI) / 180;
  const along = length / 2;
  const across = (width * Math.cos((dip * Math.PI) / 180)) / 2;
  const cosLat = Math.cos((input.lat0 * Math.PI) / 180);
  const corner = (u: number, v: number) => ({
    lat: input.lat0 + (u * Math.cos(strike) - v * Math.sin(strike)) / KM_PER_DEGREE,
    lon: input.lon0 + (u * Math.sin(strike) + v * Math.cos(strike)) / (KM_PER_DEGREE * cosLat),
  });

  return {
    length,
    width,
    dislocation,
    seismic_moment: moment,
    tsunami_warning: warningFor(input.Mw, input.h),
    distance_to_coast: 62.4,
    azimuth,
    dip,
    epicenter_location: "mar",
    rectangle_parameters: { L: length * 1e3, W: width * 1e3, azimuth, dip },
    rectangle_corners: [
      corner(-along, -across),
      corner(along, -across),
      corner(along, across),
      corner(-along, across),
    ],
  };
}

/** Arrival times at the ports for an earthquake, from a constant wave speed. */
export function travelTimesFor(input: EarthquakeInput): TravelTimes {
  const start = Date.parse(input.origin);
  const arrival_times: Record<string, string> = {};
  const distances: Record<string, number> = {};
  for (const [port, lat, lon] of PORTS) {
    const km = haversineKm(input.lat0, input.lon0, lat, lon);
    const minutes = Math.round((km / WAVE_KM_PER_HOUR) * 60);
    arrival_times[port] = new Date(start + minutes * 60_000).toISOString().replace(".000Z", "Z");
    distances[port] = Math.round(km * 10) / 10;
  }
  return { arrival_times, distances };
}
