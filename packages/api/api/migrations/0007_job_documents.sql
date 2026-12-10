-- The small JSON outputs of a completed job, by output name: the input, the
-- runtime, the grid headers, the station records and the tides. A page reads
-- them with the job instead of fetching each from object storage. Retention
-- keeps them, as it keeps the calculation and the travel times.
ALTER TABLE compute.jobs
  ADD COLUMN documents jsonb NOT NULL DEFAULT '{}'::jsonb;
