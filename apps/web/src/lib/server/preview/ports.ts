// Ports along the Peruvian and northern Chilean coast, as in the engine's station list.
export const PORTS: [name: string, lat: number, lon: number][] = [
  ["Talara", -4.5751, -81.2827],
  ["Salaverry", -8.2279, -78.9818],
  ["Callao", -12.0689, -77.1667],
  ["Pisco", -13.8061, -76.2919],
  ["San Juan", -15.3556, -75.1603],
  ["Matarani", -17.001, -72.1088],
  ["Ilo", -17.6445, -71.3486],
  ["Arica", -18.4758, -70.3232],
];

export const WAVE_KM_PER_HOUR = 700;

export function haversineKm(lat1: number, lon1: number, lat2: number, lon2: number): number {
  const rad = Math.PI / 180;
  const a =
    Math.sin(((lat2 - lat1) * rad) / 2) ** 2 +
    Math.cos(lat1 * rad) * Math.cos(lat2 * rad) * Math.sin(((lon2 - lon1) * rad) / 2) ** 2;
  return 2 * 6371 * Math.asin(Math.sqrt(a));
}
