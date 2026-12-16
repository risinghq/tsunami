-- The quakes service's forecasts, one summary per event. The service writes
-- rows through the compute API, which reads them back with one query instead
-- of reading an index file from storage on every request.
CREATE TABLE compute.forecasts (
  event text PRIMARY KEY,
  origin text NOT NULL,
  summary jsonb NOT NULL,
  updated_at timestamptz NOT NULL DEFAULT now()
);

CREATE INDEX forecasts_origin_idx ON compute.forecasts (origin DESC);
