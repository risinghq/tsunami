import type { QuakeForecast, QuakeForecastDetail } from "@tsdhn/api-client";
import { describe, expect, it } from "vitest";

import { isForecast, readRecords } from "#lib/forecast.js";

import { createForecastPreview, FORECAST_FILES_PREFIX } from "./forecast-events.js";

const preview = createForecastPreview();

function call(path: string): Response {
  const response = preview.api(path);
  if (response === undefined) throw new Error(`no forecast route for ${path}`);
  return response;
}

function follow(path: string): Response {
  const response = call(path);
  expect(response.status).toBe(307);
  return preview.file(response.headers.get("location") ?? "");
}

describe("preview forecasts", () => {
  it("lists one forecast in each end state, newest first", async () => {
    const { forecasts } = (await call("/api/v1/forecasts").json()) as {
      forecasts: QuakeForecast[];
    };
    const origins = forecasts.map((forecast) => Date.parse(forecast.origin));
    expect(origins).toEqual([...origins].sort((a, b) => b - a));
    expect(forecasts.map((forecast) => forecast.status).sort()).toEqual([
      "completed",
      "failed",
      "running",
    ]);
  });

  it("serves every file a completed forecast names", async () => {
    const forecast = (await call("/api/v1/forecasts/pv0000pr01").json()) as QuakeForecastDetail;
    expect(isForecast(forecast.files)).toBe(true);
    expect(readRecords(forecast.documents ?? {}).stations).toBeDefined();
    const statuses = forecast.files.map(
      (name) => follow(`/api/v1/forecasts/pv0000pr01/files/${encodeURIComponent(name)}`).status,
    );
    expect(statuses).toEqual(forecast.files.map(() => 200));
  });

  it("answers 404 for an unknown forecast and an unknown file", () => {
    expect(call("/api/v1/forecasts/nothing").status).toBe(404);
    expect(call("/api/v1/forecasts/pv0000pr02/files/ttt.json").status).toBe(404);
    expect(preview.file(`${FORECAST_FILES_PREFIX}pv0000pr03/ttt.json`).status).toBe(404);
  });

  it("leaves other paths to the rest of the stub", () => {
    expect(preview.api("/api/v1/quakes")).toBeUndefined();
  });
});
