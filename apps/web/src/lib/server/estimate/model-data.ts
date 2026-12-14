import stations from "../../../../../../packages/tsdhn/tsdhn/data/stations.json" with { type: "json" };

import { type Matrix, readMatFile } from "./mat-file.js";

/** The model's files that the estimate reads, as they are in `model/`. */
export interface ModelFiles {
  /** pacifico.mat: heights of the Pacific on a regular grid. */
  bathymetry: ArrayBuffer;
  /** maper1.mat: points of the South American coast. */
  coast: ArrayBuffer;
  /** mecfoc.dat: Global CMT focal mechanisms. */
  mechanisms: string;
}

export interface Mechanism {
  lon: number;
  lat: number;
  strike: number;
  dip: number;
}

export interface Place {
  name: string;
  lon: number;
  lat: number;
}

export interface ModelData {
  /** The sea floor or land height in metres; positive is land. */
  heightAt: (lon: number, lat: number) => number;
  /** Longitude and latitude pairs. */
  coast: [number, number][];
  mechanisms: Mechanism[];
  ports: Place[];
}

function matrix(matrices: Map<string, Matrix>, name: string): Matrix {
  const found = matrices.get(name);
  if (found === undefined) throw new Error(`the model file has no matrix ${name}`);
  return found;
}

/** The cell of an evenly spaced axis that holds `value`, and how far into it the value is. */
function locate(axis: ArrayLike<number>, value: number): [index: number, weight: number] {
  const step = (axis[axis.length - 1] - axis[0]) / (axis.length - 1);
  const position = (value - axis[0]) / step;
  // Beyond the axis the nearest cell extrapolates.
  const index = Math.min(Math.max(Math.floor(position), 0), axis.length - 2);
  return [index, position - index];
}

/** Bilinear interpolation over the grid, whose longitudes run east from 0 to 360. */
function interpolator(matrices: Map<string, Matrix>): ModelData["heightAt"] {
  const heights = matrix(matrices, "A");
  const east = matrix(matrices, "xa").values;
  const north = matrix(matrices, "ya").values;
  const at = (row: number, column: number) => heights.values[column * heights.rows + row];
  return (lon, lat) => {
    const [column, x] = locate(east, lon + 360);
    const [row, y] = locate(north, lat);
    const south = at(row, column) * (1 - x) + at(row, column + 1) * x;
    const beyond = at(row + 1, column) * (1 - x) + at(row + 1, column + 1) * x;
    return south * (1 - y) + beyond * y;
  };
}

function mechanismsOf(table: string): Mechanism[] {
  return table
    .trim()
    .split("\n")
    .map((line) => {
      const [lon, lat, strike, dip] = line.trim().split(/\s+/u).map(Number);
      return { lon, lat, strike, dip };
    });
}

export async function readModelData(files: ModelFiles): Promise<ModelData> {
  const [pacific, outline] = await Promise.all([
    readMatFile(files.bathymetry),
    readMatFile(files.coast),
  ]);
  const { rows, values } = matrix(outline, "A");
  return {
    heightAt: interpolator(pacific),
    coast: Array.from({ length: rows }, (_, row) => [values[row], values[rows + row]]),
    mechanisms: mechanismsOf(files.mechanisms),
    ports: stations.map(({ name, lon, lat }) => ({ name, lon, lat })),
  };
}
