# Architecture

This page says what each component owns and where its code lives. For how a
simulation moves between them, read [Jobs](jobs.md). For the tables, read
[Database](database.md). For running the services, read [Deploy](deploy.md).

## System

```text
Browser
  |
  v
SvelteKit web app, a Cloudflare Worker
  |-- users, sessions, simulations and their job queue in D1
  |-- run outputs, forecast copies and quake maps in R2
  ^
  |  HTTPS: /api/worker/ (claim, beat, report, upload)
  |         /api/ (forecasts and quakes, bearer token)
  |
Simulation hosts
  |-- worker -> tsdhn engine -> outputs uploaded through the Worker
  |-- on one host: the quakes service, which queues forecasts
```

The web app runs on Cloudflare ([Deploy](deploy.md#web-worker)). It owns every
durable record. A simulation host runs a worker that enrolls once with a code
from `/admin`, then claims runs, reports progress and uploads outputs over the
Worker's `/api/worker/` routes ([Jobs](jobs.md#run)). A host holds no database
or bucket credential, and any number of hosts can join.
[Deploy](deploy.md#add-a-worker-host) describes the setup.

One simulation host also runs the [quakes](quakes.md) service, which queues
[forecasts](forecasts.md). It calls the Worker's `/api/` routes with
`COMPUTE_API_TOKEN`, which never reaches a browser.

## Repository layout

```text
.github/                  Contributing guide and workflows
apps/web/                 SvelteKit web app
deploy/                   Container images and production Compose files
docs/                     Project manual
model/                    Model inputs and Fortran reference programs
packages/tsdhn/           Simulation engine, its two models and researcher CLI
packages/tsunami/         Okada sources, propagation, flooding, observations, strong motion, hazard
packages/tsdhn-ttt/       Travel-time grids from a bathymetry grid
packages/services/        Worker, forecasts and quakes services
packages/tsdhn-parity/    Comparison with MATLAB and Fortran output
scripts/                  Parity tools, fixture capture, Slab2 data, env setup and CI path filter
mise.toml                 Project tasks
```

## Responsibilities

### Web app

The web app owns:

- users, sessions, accounts, and verification records;
- simulations: owner, submitted parameters, status, results and the names of
  their output files;
- the job queue: each run's wave and flood jobs, their progress, leases,
  attempts, retry times and enrolled workers;
- forecasts and quakes, written through its service routes;
- authentication, ownership checks, and user-facing responses.

### Worker

A worker owns its job while it holds the lease:

- the work directory and checkpoints on its host;
- the engine run and its progress reports;
- uploading the outputs before it reports the job complete.

It knows nothing about users or sessions. A lost lease (409) stops the job.

### Shared state across hosts

Several workers on several hosts act on the same jobs. Each row names the state,
who may move it and when. [Jobs](jobs.md#states) holds the transition rules.

| State                         | Moved by                        | When                                                                                             |
| ----------------------------- | ------------------------------- | ------------------------------------------------------------------------------------------------ |
| Job `queued`                  | The Worker                      | A run is submitted, a worker shuts down, or a transient failure or lapsed lease leaves attempts. |
| Job `running`, lease          | A worker on any host            | It claims a queued job and renews the lease with each beat. One worker holds a lease.            |
| Job `completed`, `failed`     | The worker that holds the lease | The lease token matches. A worker whose lease lapsed gets 409 and writes nothing.                |
| Job failed after its attempts | The Worker, on the next claim   | Its lease lapsed and no attempt is left.                                                         |
| Run status                    | The Worker                      | Recomputed from its jobs after every change to one of them.                                      |
| Output objects                | The worker that holds the lease | It uploads before it reports `completed`. An R2 lifecycle rule deletes them after 90 days.       |
| Workspace and checkpoints     | The worker on that host         | Under the workspace lock. No other host reads it, so a job that moves starts over.               |

### Simulation engine

The `tsdhn` package owns the scientific calculation, the pipeline order, the run
directory, checkpoints and output files. It does not depend on web users, queues
or object storage. [Pipeline](pipeline.md) describes its stages.
[Science](science.md) records its numerical rules.

### Preview mode

`bun --filter web serve:preview` runs the web app on a local D1 database and R2
bucket that it seeds at every start:

- six simulations with their output files, forecasts and quake maps;
- one demo user, signed in on the first request.

No worker runs, so a run submitted in the preview stays queued. The launcher,
`apps/web/scripts/preview.ts`, ignores `.env` files and refuses to start under
`NODE_ENV=production`.

### Output storage

The worker uses local disk while a simulation runs. The work directory holds
intermediate files and the checkpoints that recovery needs. Checkpoints stay on
the host that wrote them, so a job that moves to another host starts over.

R2 stores the large output files under `simulations/{id}/outputs/`: grids, PDFs,
SVG and CSV. Small JSON outputs and the calculation live in the simulation row
([Jobs](jobs.md#outputs)). The Worker streams downloads from R2 after the
ownership check. Outputs expire 90 days after the run started
([Jobs](jobs.md#expired-outputs)).

### Health signals

Each long-running service tells its supervisor whether it can work. The
supervisor only reads these signals. [Deploy](deploy.md#health-checks) lists
which check reads which.

| Service | Signal               | Healthy                           | Unhealthy                        |
| ------- | -------------------- | --------------------------------- | -------------------------------- |
| Web     | `GET /health`        | 200, D1 answers                   | 503                              |
| Worker  | heartbeat file mtime | Fresh: touched less than 60 s ago | Absent or stale                  |
| Quakes  | heartbeat file mtime | Touched within a poll plus 20 min | Absent or stale: a poll is stuck |

The worker owns its heartbeat file, named by `TSDHN_WORKER_HEARTBEAT_FILE`. It
touches the file each time the Worker answers a claim or a lease beat. A claim
waits at most 20 seconds and a beat runs every 30, so a fresh file means the
worker runs and reaches the Worker. Its states:

- **Absent**: no answer since the container's file system was created.
- **Fresh**: the last answer came less than 60 seconds ago.
- **Stale**: the last answer is 60 seconds old or more. The Worker is
  unreachable or the process is stuck. A restarted container keeps the previous
  file, stale until the first answer.

Only the worker touches the file, and nothing deletes it. The 60-second limit
belongs to the health check in `deploy/compose.prod.yml`, so the worker never
decides that it is unhealthy. A worker started without
`TSDHN_WORKER_HEARTBEAT_FILE` writes no file.

## Where the code is

### Engine

| Behavior                                | Code                                            |
| --------------------------------------- | ----------------------------------------------- |
| Run setup and model dispatch            | `packages/tsdhn/tsdhn/engine.py`                |
| Output files and their collection       | `packages/tsdhn/tsdhn/outputs.py`               |
| Source parameters and arrival estimates | `packages/tsdhn/tsdhn/calculator.py`            |
| Forecast model                          | `packages/tsdhn/tsdhn/forecast.py`              |
| Coastal flood stage                     | `packages/tsdhn/tsdhn/flood.py`                 |
| Legacy stages and their order           | `packages/tsdhn/tsdhn/legacy/model.py`          |
| Legacy fault geometry and input files   | `packages/tsdhn/tsdhn/legacy/fault_plane.py`    |
| Legacy deformation                      | `packages/tsdhn/tsdhn/legacy/deform.py`         |
| Legacy propagation and checkpoints      | `packages/tsdhn/tsdhn/legacy/propagation.py`    |
| Legacy report transformations           | `packages/tsdhn/tsdhn/legacy/render/`           |
| PDF maps through the tidemap binary     | `packages/tsdhn/tsdhn/legacy/render/tidemap.py` |
| Travel-time grids                       | `packages/tsdhn-ttt/tsdhn_ttt/`                 |
| Sources, propagation and scenarios      | `packages/tsunami/tsunami/`                     |
| Model resolution and validation         | `packages/tsdhn/tsdhn/runtime.py`               |
| Versioned model installation            | `packages/tsdhn/tsdhn/assets.py`                |
| Researcher commands                     | `packages/tsdhn/tsdhn/cli/`                     |

### Simulation hosts

The worker and the quakes service share one package, `packages/services`, and
one image. The paths below start at `packages/services/tsdhn_services/`.

| Behavior                               | Code                            |
| -------------------------------------- | ------------------------------- |
| Worker entry point and settings        | `worker/main.py`, `settings.py` |
| Enrollment and the kept token          | `worker/credential.py`          |
| Claim loops and their backoff          | `worker/loop.py`                |
| One job: lease, run, report, give back | `worker/job.py`                 |
| Simulation process and its pipe        | `worker/kernel.py`              |
| Client for the site's worker routes    | `worker/site.py`                |
| Workspace lock and sweep               | `worker/workspace.py`           |
| Start-time check for model data        | `worker/model_assets.py`        |
| Quakes entry point and settings        | `quakes/main.py`, `settings.py` |
| Quake poll and maps                    | `quakes/maps.py`                |
| Automatic forecasts                    | `quakes/forecasts.py`           |
| Client for the site's service routes   | `quakes/site.py`                |
| Clients for the earthquake catalogues  | `quakes/aceldat.py`, `usgs.py`  |

### Web app

| Behavior                                | Code                                            |
| --------------------------------------- | ----------------------------------------------- |
| D1 tables                               | `apps/web/src/lib/server/db/schema.ts`          |
| Submission and simulation queries       | `apps/web/src/lib/server/simulations.ts`        |
| Run queue: enqueue and claim            | `apps/web/src/lib/server/jobs/runs.ts`          |
| A held lease: heartbeat, complete, fail | `apps/web/src/lib/server/jobs/leases.ts`        |
| Run status settled from its jobs        | `apps/web/src/lib/server/jobs/settle.ts`        |
| Worker routes                           | `apps/web/src/lib/server/jobs/worker-api.ts`    |
| Enrollment and worker credentials       | `apps/web/src/lib/server/jobs/workers.ts`       |
| Worker, queue and run views for admins  | `apps/web/src/lib/server/jobs/overview.ts`      |
| Service routes for forecasts            | `apps/web/src/lib/server/jobs/service-api.ts`   |
| Output files a run publishes            | `packages/tsdhn/tsdhn/data/outputs.json`        |
| Output downloads from R2                | `apps/web/src/lib/server/run-files.ts`          |
| Simulation view for pages               | `apps/web/src/lib/server/simulation-details.ts` |
| Forecast pages                          | `apps/web/src/lib/server/forecasts.ts`          |
| Quake storage and feed                  | `apps/web/src/lib/server/quakes.ts`             |
| Quake and forecast join into events     | `apps/web/src/lib/server/events.ts`             |
| Admin check                             | `apps/web/src/lib/server/admin.ts`              |
| Service token check                     | `apps/web/src/lib/server/service-auth.ts`       |
| Estimate of a source and its arrivals   | `apps/web/src/lib/server/estimate/`             |
| Calculation request and result types    | `apps/web/src/lib/schema/compute.ts`            |
| Preview launcher and refusal rules      | `apps/web/scripts/preview.ts`                   |
| Preview seed data                       | `apps/web/src/lib/server/preview/database.ts`   |
| Preview demo sign-in                    | `apps/web/src/lib/server/preview/hook.ts`       |

### Parity

| Behavior                                | Code                                            |
| --------------------------------------- | ----------------------------------------------- |
| Input-case generation                   | `packages/tsdhn-parity/tsdhn_parity/cases.py`   |
| Checkpoint and trace types              | `packages/tsdhn-parity/tsdhn_parity/trace.py`   |
| Comparisons and tolerances              | `packages/tsdhn-parity/tsdhn_parity/compare.py` |
| Python, Fortran and saved-trace runners | `packages/tsdhn-parity/tsdhn_parity/adapters/`  |
| Cases, readers, tolerances and data     | `packages/tsdhn/tests/parity/<unit>/`           |
