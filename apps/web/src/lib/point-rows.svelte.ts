import { decimalText, parseDecimal } from "#lib/decimal.js";
import type { Corner } from "#lib/forecast-grid.js";
import type { Point } from "#lib/schema/earthquake.js";

/** A row as typed. */
interface PointText {
  name: string;
  lat: string;
  lon: string;
}

/** A row as parsed: null for an empty coordinate, NaN for text that is no number. */
export interface ParsedPoint {
  name: string;
  lat: number | null;
  lon: number | null;
}

const coordinate = (text: string) => parseDecimal(text, { hemisphere: true }) ?? null;

/** The rows of the user's own points. Each keeps what was typed; `onchange` gets the values. */
export class PointRows {
  rows = $state<PointText[]>([]);
  /** The row the next tap on the map places, or null when the tap moves the epicentre. */
  picking = $state<number | null>(null);
  readonly #onchange: (points: ParsedPoint[]) => void;

  constructor(initial: readonly Point[], onchange: (points: ParsedPoint[]) => void) {
    this.rows = initial.map(({ name, lat, lon }) => ({
      name,
      lat: decimalText(lat),
      lon: decimalText(lon),
    }));
    this.#onchange = onchange;
  }

  /** Report the rows after an edit. */
  sync(): void {
    this.#onchange(
      this.rows.map(({ name, lat, lon }) => ({
        name,
        lat: coordinate(lat),
        lon: coordinate(lon),
      })),
    );
  }

  add(): void {
    this.rows.push({ name: "", lat: "", lon: "" });
    this.sync();
  }

  remove(index: number): void {
    this.rows.splice(index, 1);
    if (this.picking === index) this.picking = null;
    else if (this.picking !== null && this.picking > index) this.picking -= 1;
    this.sync();
  }

  togglePicking(index: number): void {
    this.picking = this.picking === index ? null : index;
  }

  /** Put the picked row at `at`. Returns false when no row was picked. */
  place(at: Corner): boolean {
    if (this.picking === null) return false;
    const row = this.rows.at(this.picking);
    this.picking = null;
    if (row) {
      row.lat = at.lat.toFixed(4);
      row.lon = at.lon.toFixed(4);
      this.sync();
    }
    return true;
  }
}
