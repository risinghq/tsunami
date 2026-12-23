const SIDES: Record<string, string> = {
  north: "norte",
  south: "sur",
  east: "este",
  west: "oeste",
  northeast: "noreste",
  northwest: "noroeste",
  southeast: "sureste",
  southwest: "suroeste",
};

/** Names around the Pacific that Spanish spells another way. */
const NAMES: Record<string, string> = {
  "Aleutian Islands": "islas Aleutianas",
  "Central America": "América Central",
  "Cook Islands": "islas Cook",
  "Fiji Islands": "Fiyi",
  "Kuril Islands": "islas Kuriles",
  "Loyalty Islands": "islas de la Lealtad",
  "New Caledonia": "Nueva Caledonia",
  "New Zealand": "Nueva Zelanda",
  "Papua New Guinea": "Papúa Nueva Guinea",
  "Solomon Islands": "islas Salomón",
  Canada: "Canadá",
  Fiji: "Fiyi",
  Japan: "Japón",
  Mexico: "México",
  Panama: "Panamá",
  Peru: "Perú",
  Philippines: "Filipinas",
  Russia: "Rusia",
  Taiwan: "Taiwán",
};

const nameOf = (name: string) =>
  name
    .replace(/^the /iu, "")
    .split(", ")
    .map(
      (part) =>
        NAMES[part] ?? part.replace(/^(.+) region$/iu, (_, of) => `región de ${nameOf(of)}`),
    )
    .join(", ");

/** The USGS's English description of a place, in Spanish. A form it does not know stays as it came. */
export function spanishPlace(place: string): string {
  const from = /^(\d+) km ([NSEW]{1,3}) of (.+)$/u.exec(place);
  if (from) return `${from[1]} km al ${from[2].replaceAll("W", "O")} de ${nameOf(from[3])}`;

  const coast = /^(off|near) the (?:(\w+) )?coast of (.+)$/iu.exec(place);
  if (coast) {
    const where = coast[1].toLowerCase() === "off" ? "frente a la costa" : "cerca de la costa";
    const side = SIDES[coast[2]?.toLowerCase()];
    return `${where}${side ? ` ${side}` : ""} de ${nameOf(coast[3])}`;
  }

  const beside = /^(\w+) of (.+)$/u.exec(place);
  const side = beside && SIDES[beside[1].toLowerCase()];
  return side ? `al ${side} de ${nameOf(beside[2])}` : nameOf(place);
}
