-- Workers outside the main host reach the API over HTTPS with their own token.
-- Only SHA-256 digests of codes and tokens are stored.
CREATE TABLE compute.worker_enrollments (
  id uuid PRIMARY KEY,
  institution text NOT NULL,
  code_hash bytea NOT NULL UNIQUE,
  created_at timestamptz NOT NULL DEFAULT now(),
  expires_at timestamptz NOT NULL,
  used_at timestamptz
);

CREATE TABLE compute.workers (
  id uuid PRIMARY KEY,
  -- The code it joined with. Each code makes at most one worker.
  enrollment_id uuid NOT NULL UNIQUE REFERENCES compute.worker_enrollments(id),
  name text NOT NULL,
  institution text NOT NULL,
  token_hash bytea NOT NULL UNIQUE,
  created_at timestamptz NOT NULL DEFAULT now(),
  revoked_at timestamptz,
  last_seen_at timestamptz,
  last_host text,
  last_image_digest text
);

CREATE INDEX workers_created_at_idx ON compute.workers(created_at DESC);
