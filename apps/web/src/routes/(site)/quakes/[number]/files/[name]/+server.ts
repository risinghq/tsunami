import { quakeNumber } from "#lib/server/quakes.js";
import { downloadStoredFile } from "#lib/server/stored-file.js";

import type { RequestHandler } from "./$types";

export const GET: RequestHandler = ({ fetch, params }) => {
  const number = quakeNumber(params.number);
  return downloadStoredFile(
    fetch,
    `/api/v1/quakes/${number}/files/${encodeURIComponent(params.name)}`,
    {
      refusals: {
        404: "Este archivo no está disponible.",
        503: "Los mapas de sismos no están disponibles por ahora.",
      },
    },
  );
};
