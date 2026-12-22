/** A file a run left for download. */
export interface RunFile {
  name: string;
  label: string;
  /** The file's format, as the page prints it; empty for a file the site does not know. */
  kind: string;
}

const MAIN_FILES: readonly RunFile[] = [
  { name: "max_height_map", label: "Mapa de altura máxima", kind: "PDF" },
  { name: "arrival_time_map", label: "Mapa de tiempos de arribo", kind: "PDF" },
  { name: "mareogram", label: "Mareogramas por puerto", kind: "SVG" },
  { name: "flood_geotiff", label: "Mapa de inundación para SIG", kind: "GeoTIFF" },
];

const OTHER_FILES: readonly RunFile[] = [
  { name: "travel_times_csv", label: "Tiempos de arribo", kind: "CSV" },
  { name: "travel_times_json", label: "Tiempos de arribo", kind: "JSON" },
  { name: "max_height_grid", label: "Grilla de altura máxima", kind: "u16" },
  { name: "max_height_grid_header", label: "Cabecera de la grilla de altura", kind: "JSON" },
  { name: "arrival_time_grid", label: "Grilla de tiempos de arribo", kind: "u16" },
  { name: "arrival_time_grid_header", label: "Cabecera de la grilla de arribo", kind: "JSON" },
  { name: "surface_frames", label: "Evolución de la superficie del mar", kind: "i8" },
  { name: "surface_frames_header", label: "Cabecera de la evolución", kind: "JSON" },
  { name: "flood_grid", label: "Grilla de inundación", kind: "u16" },
  { name: "flood_grid_header", label: "Cabecera de la grilla de inundación", kind: "JSON" },
  { name: "flood_summary", label: "Resumen de la inundación", kind: "JSON" },
  { name: "flood_runtime", label: "Datos del modelo de la inundación", kind: "JSON" },
  { name: "station_records", label: "Registros por estación", kind: "JSON" },
  { name: "tides", label: "Marea por estación", kind: "JSON" },
  { name: "calculation", label: "Parámetros de la fuente", kind: "JSON" },
  { name: "input", label: "Datos de entrada", kind: "JSON" },
  { name: "runtime", label: "Entorno de ejecución", kind: "JSON" },
];

const MAIN_NAMES = new Set(MAIN_FILES.map((file) => file.name));
const OTHER_BY_NAME = new Map(OTHER_FILES.map((file) => [file.name, file]));

/** The files behind a run's outputs: the maps a reader wants first, then the rest in run order. */
export function runFiles(outputs: readonly string[]): { main: RunFile[]; other: RunFile[] } {
  return {
    main: MAIN_FILES.filter((file) => outputs.includes(file.name)),
    other: outputs
      .filter((name) => !MAIN_NAMES.has(name))
      .map((name) => OTHER_BY_NAME.get(name) ?? { name, label: name, kind: "" }),
  };
}
