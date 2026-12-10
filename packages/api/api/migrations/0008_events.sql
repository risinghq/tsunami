-- The quakes service's maps and forecasts. A row holds an event's summary and,
-- for a quake, its small map files (grid headers, station GeoJSON, the tide-map
-- spec) by file name; object storage keeps only the grids. The service writes
-- rows through the compute API, which reads them back with one query instead
-- of reading an index file from storage on every request.
CREATE TABLE compute.quakes (
  number integer PRIMARY KEY,
  origin text NOT NULL,
  summary jsonb NOT NULL,
  documents jsonb NOT NULL DEFAULT '{}'::jsonb,
  updated_at timestamptz NOT NULL DEFAULT now()
);

CREATE INDEX quakes_origin_idx ON compute.quakes (origin DESC);

CREATE TABLE compute.forecasts (
  event text PRIMARY KEY,
  origin text NOT NULL,
  summary jsonb NOT NULL,
  updated_at timestamptz NOT NULL DEFAULT now()
);

CREATE INDEX forecasts_origin_idx ON compute.forecasts (origin DESC);
