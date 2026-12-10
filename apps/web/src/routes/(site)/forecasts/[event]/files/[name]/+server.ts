import { forecastEvent, UNAVAILABLE } from "#lib/server/forecasts.js";
import { relayStoredFile } from "#lib/server/stored-file.js";

import type { RequestHandler } from "./$types";

export const GET: RequestHandler = ({ fetch, params, request }) => {
  const event = forecastEvent(params.event);
  return relayStoredFile(
    fetch,
    `/api/v1/forecasts/${event}/files/${encodeURIComponent(params.name)}`,
    {
      refusals: {
        404: "Este archivo no está disponible.",
        503: UNAVAILABLE,
      },
      request,
    },
  );
};
