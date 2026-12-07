-- The remote worker that holds the job's current attempt, or NULL when a
-- worker on the main host runs it. Kept after the job ends, so an operator can
-- find every result one worker produced.
ALTER TABLE compute.jobs
  ADD COLUMN remote_worker_id uuid REFERENCES compute.workers(id);

CREATE INDEX jobs_remote_worker_id_idx ON compute.jobs(remote_worker_id)
  WHERE remote_worker_id IS NOT NULL;
