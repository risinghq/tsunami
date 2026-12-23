/** "20.5°S 70.5°O". */
export function formatCoordinates(lat: number, lon: number): string {
  const ns = lat < 0 ? "S" : "N";
  const ew = lon < 0 ? "O" : "E";
  return `${Math.abs(lat).toFixed(1)}°${ns} ${Math.abs(lon).toFixed(1)}°${ew}`;
}

type HeightUnit = "mm" | "cm" | "m";

/** Centimetres below a metre, as tide gauges give a sea level, and millimetres below 1 cm. */
function heightUnit(metres: number): HeightUnit {
  if (Math.abs(metres) < 0.0095) return "mm";
  return Math.abs(metres) < 1 ? "cm" : "m";
}

function heightIn(unit: HeightUnit, metres: number): string {
  if (unit === "m") return metres.toFixed(2);
  return `${Math.round(metres * (unit === "cm" ? 100 : 1000))}`;
}

export function formatHeight(metres: number): string {
  const unit = heightUnit(metres);
  return `${heightIn(unit, metres)} ${unit}`;
}

/** An area or a distance: two decimals under 10, so a flood of a few blocks does not read as none. */
export function formatMeasure(value: number): string {
  return value.toFixed(value < 10 ? 2 : 1);
}

/** "42–88 cm" or "0.80–1.20 m", in the unit of the higher one, or one height when both read the same. */
export function formatHeightRange(low: number, high: number): string {
  const unit = heightUnit(high);
  const from = heightIn(unit, low);
  const to = heightIn(unit, high);
  return from === to ? `${to} ${unit}` : `${from}–${to} ${unit}`;
}

export function formatMagnitude(mw: number): string {
  return mw.toFixed(1);
}

const relative = new Intl.RelativeTimeFormat("es", { numeric: "auto", style: "short" });
const absolute = new Intl.DateTimeFormat("es-PE", { dateStyle: "medium", timeStyle: "short" });

const UNITS: [Intl.RelativeTimeFormatUnit, number][] = [
  ["day", 86_400_000],
  ["hour", 3_600_000],
  ["minute", 60_000],
];

const day = new Intl.DateTimeFormat("es-PE", { day: "numeric", month: "short", timeZone: "UTC" });

/** "hace 5 h" for recent times, a date and time after a week. */
export function formatWhen(date: Date, now = new Date()): string {
  return relativeWithinWeek(date, now) ?? absolute.format(date);
}

/** "hace 5 h" for recent times, "15 dic." after a week, for a narrow space. */
export function formatWhenShort(date: Date, now = new Date()): string {
  return relativeWithinWeek(date, now) ?? day.format(date);
}

function relativeWithinWeek(date: Date, now: Date): string | undefined {
  const diff = date.getTime() - now.getTime();
  if (Math.abs(diff) > 7 * 86_400_000) return undefined;
  for (const [unit, size] of UNITS) {
    if (Math.abs(diff) >= size) return relative.format(Math.round(diff / size), unit);
  }
  return "ahora";
}

/** "23 oct 2026, 14:30", read in UTC. */
export function formatInstant(date: Date): string {
  return new Intl.DateTimeFormat("es-PE", {
    dateStyle: "medium",
    timeStyle: "short",
    timeZone: "UTC",
    hourCycle: "h23",
  }).format(date);
}

export function formatDate(date: Date): string {
  return new Intl.DateTimeFormat("es-PE", {
    dateStyle: "medium",
    timeZone: "UTC",
  }).format(date);
}
