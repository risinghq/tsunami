# Database

The web app and the compute service can share one PostgreSQL server. Separate
schemas and roles keep their writes independent.

The database owner runs migrations and owns every schema and table. Runtime
services connect with restricted roles.

## Web tables

The web app creates and writes its own tables in `public`. The simulation table
holds:

```text
id
user_id
params
submission_error
created_at
```

The web runtime role reads and writes the web tables and reads `compute.jobs`.
It cannot change compute jobs, read queue tables or run schema changes. The
table definition in `apps/web/src/lib/server/db/compute.ts` is used for reads
only and is excluded from web migrations.

## Compute tables

The compute service creates and writes `compute.jobs` and the `task_queue`
schema that pgjob owns. `compute.jobs.simulation_id` links a compute job to the
web simulation. It is unique, so a repeated submission returns the same job.
`compute.jobs.documents` holds a finished job's small outputs as JSON; R2 holds
only its large files.

`compute.quakes` holds each [quake map](quakes.md): its summary and its small
files (grid headers, stations, the map spec) keyed by file name.
`compute.forecasts` holds each [forecast](forecasts.md) summary. The quakes
service writes both through the compute API and never connects to the database.

`tsdhn-compute-migrate` applies the numbered files in
`packages/api/api/migrations/` in name order. It records each applied file in
`compute.schema_migrations` and rolls a failing file back. The files do not
migrate an existing database: to change the schema, edit the file that creates
the table and rebuild the database. To rebuild a local database from scratch,
run `mise run db:reset`, which deletes the project-local PostgreSQL cluster
under `.data/postgres`.

## Compute roles

Three restricted runtime roles are provisioned after the compute and queue
migrations by `tsdhn-queue-grants`. None can run schema changes, and row-level
security scopes each to the deployment's queue.

| Role                    | Process          | Queue capability                 | `compute.jobs`     |
| ----------------------- | ---------------- | -------------------------------- | ------------------ |
| `COMPUTE_PRODUCER_ROLE` | API              | enqueue and read (`PRODUCE`)     | `SELECT`, `INSERT` |
| `COMPUTE_WORKER_ROLE`   | worker           | claim and transition (`CONSUME`) | `SELECT`, `UPDATE` |
| `COMPUTE_PURGER_ROLE`   | worker retention | inspect plus delete queue jobs   | none               |

The producer also has `SELECT`, `INSERT` and `UPDATE` on `compute.quakes` and
`compute.forecasts`.

Only a worker with `TSDHN_RETENTION_ENABLED` on connects as the purger. Worker
hosts turn it off and hold no purger password.

The producer also reads `runtime_heartbeats`, for the admin overview's worker
list. It cannot write one, and it cannot claim a job. The worker cannot insert
or delete a queue job. The purger cannot reach `compute.jobs`. Deleting a queue
job cascades to its attempt history, so retention has its own credential instead
of using the consumer role.

`tsdhn-queue-grants` explicitly revokes `INSERT` on `task_queue.jobs` after
pgjob's `CONSUME` capability grants it. Row-level security scopes `jobs` and
`job_attempts` to the deployment's queue. pgjob has no per-queue row-level
security on `concurrency_slots` or `runtime_heartbeats`, so this arrangement is
acceptable only for a single-queue deployment.

The API, the worker and the purger each need their own configured password. None
falls back to the owner URL, which only migrations and provisioning use.

Each runtime role is `NOSUPERUSER`, `NOCREATEDB`, `NOCREATEROLE`, `NOBYPASSRLS`,
`NOREPLICATION` and `NOINHERIT`, with no inherited role membership. Provisioning
is repeatable. Running it again removes any grant or membership added by hand.

The web role is provisioned by `tsdhn-compute-migrate` and `tsdhn-web-grants`.
`mise run db:migrate` and the Compose stack run both. See [Deploy](deploy.md).
