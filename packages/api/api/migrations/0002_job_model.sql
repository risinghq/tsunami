-- The model that runs a job: the legacy GMT pipeline or the forecast grids
-- (tsdhn.forecast). Jobs queued before this column ran the legacy pipeline.
ALTER TABLE compute.jobs
  ADD COLUMN model text NOT NULL DEFAULT 'legacy'
  CHECK (model IN ('legacy', 'forecast'));
