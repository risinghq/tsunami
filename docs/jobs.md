# Jobs

A run is one row in the D1 `simulation` table, the record a researcher sees. It
splits into jobs in the `job` table: a `wave` job that computes the tsunami, and
a `flood` job when the input floods a coast. A job is the queue entry and the
lease a worker holds. A worker on a simulation host claims a job over HTTPS,
runs the engine, uploads the files to R2 and reports the result. The two jobs of
a run go to different workers and run at the same time. This page follows a run
through those stages and states the rules that keep them consistent.
[Architecture](architecture.md) says which component owns what.

The queue lives in `apps/web/src/lib/server/jobs/runs.ts`. A worker's actions
under a lease are in `leases.ts`, the run status settled from its jobs is in
`settle.ts` and the worker routes are in `worker-api.ts`. The Python side is in
`packages/services/tsdhn_services/worker/`: `loop.py` claims jobs, `job.py` runs
one and reports how it ended, and `site.py` calls the worker routes.

## States

| State       | Meaning                                                      |
| ----------- | ------------------------------------------------------------ |
| `queued`    | The job waits for a worker, or for its retry backoff.        |
| `running`   | A worker holds a lease on the job and is running the engine. |
| `completed` | The outputs were uploaded and the result is stored.          |
| `failed`    | The job cannot continue.                                     |

A run's state sums up its jobs. It is `failed` when a job failed, `completed`
when every job completed, `running` when a job runs, and `queued` otherwise. The
run shows the status line of its unfinished wave job first, since a researcher
waits on it. After every change to a job, one statement recomputes the run.

## Submit

A signed-in researcher submits the form. The Worker validates it, creates the
run ID and inserts the run with its `queued` jobs, each with `available_at` set
to now. The browser opens `/simulations/{id}`. The model is `legacy` (the
pipeline and its reports) or `forecast` (grids and station records,
[Pipeline](pipeline.md#forecast-model)). The input of a `forecast` run may name
a `flood`: a coast and the elevation model of its land. The run then gets a
flood job beside its wave job ([Inundation](inundation.md)), which can take over
an hour.

The forecasts service on zeus submits its runs through `POST /api/jobs` with the
bearer `COMPUTE_API_TOKEN`. It names the run ID itself, so a repeated request
returns the run queued before under that ID instead of a second one. Those runs
have no owner and do not show in any researcher's list.

## Run

### Enroll

A worker trades a one-time enrollment code for a token on its first start. An
admin creates the code on `/admin`, and any signed-in user on `/machines`; it
starts with `tse_` and lasts seven days. A user holds at most 3 unused codes. A
code from `/admin` enrolls one of our machines: approved, with no owner. A code
from `/machines` enrolls a machine the user lends: the worker's `owner_id` names
that user, who can revoke it there. It is approved at once when the user is an
admin, and otherwise waits for an admin to approve it on `/admin`.
`POST /api/worker/enroll` spends the code in the same update that checks it and
answers 201 with a token that starts with `tsw_`, or 403 for an unknown, used or
expired code. D1 keeps only the SHA-256 of codes and tokens. The worker keeps
its token in a credential file readable by its user only. Every later call sends
it as a bearer token; a revoked token gets 401.

### Claim

`POST /api/worker/jobs/claim` holds the request for up to 20 seconds, checking
every 2 seconds, and answers 204 when nothing is claimable. A worker that is not
approved yet waits the 20 seconds and gets 204 without a check, so it idles
until an admin approves it. Each check first fails every lapsed lease that has
used its three attempts. It then takes the oldest `queued` job whose
`available_at` has passed, or a `running` job whose lease lapsed with attempts
left.

The claim names in `kinds` the jobs the worker takes: `wave`, `flood` or both. A
worker sets them with `TSDHN_WORKER_KINDS` and takes `wave` by default. A worker
that takes both kinds and runs more than one job at once keeps its first slot
for wave jobs, so a flood never holds up a forecast. A flood simulation runs at
niceness 10
([`kernel.py`](../packages/services/tsdhn_services/worker/kernel.py)), so a
forecast on the same host takes the CPU from it. The site reads `kinds` from our
own workers only. A lent machine gets only wave jobs, because a flood's
[recompute](#recompute) can cost over an hour.

A claim writes a new `lease_token`, raises `attempt` by one, sets the lease to
expire in 120 seconds and keeps the first `started_at`. The worker gets the job
ID, kind, lease token, attempt, lease length, model and input.

### Lease

Every call a worker makes about a job carries its lease token. The Worker
accepts it only while the job is `running` under that worker and token. Any
other call gets 409, "This worker no longer holds the job; stop running it", and
the worker stops without reporting. A job taken over after a lapsed lease
therefore cannot be completed or failed by the attempt it replaced.

The worker heartbeats every quarter of the lease, and each heartbeat sets the
lease to expire 120 seconds later. A missed beat is not retried; the next one
renews the lease, so a lease survives a few lost beats.

### Progress

The engine reports its step, step index and total, and once known the
calculation and arrival times. A long step also reports the fraction of it that
is done, which the simulation page shows as a percent. `POST .../progress`
stores the fields it was given on the job and leaves the others alone; a new
step clears the fraction. The run keeps the calculation and arrival times from
its wave job only. The simulation page polls `/simulations/{id}/status` every 2
seconds until the run finishes. A failed poll retries after 5 seconds, doubling
up to a minute, and gives up after six failures.

### Outputs

[`packages/tsdhn/tsdhn/data/outputs.json`](../packages/tsdhn/tsdhn/data/outputs.json)
lists every output and the kind of job that makes it. The flood job makes
`flood_grid`, `flood_grid_header`, `flood_geotiff`, `flood_summary` and
`flood_runtime`; the wave job makes the rest. The engine and the site both read
it. Each output has one storage:

| Storage    | Where                                   | Examples                                      |
| ---------- | --------------------------------------- | --------------------------------------------- |
| `result`   | its own column on the row               | `calculation`, `travel_times_json`            |
| `document` | the row's `documents` JSON              | input, runtime, grid headers, stations, tides |
| `object`   | R2 at `simulations/{id}/outputs/{name}` | grids, frames, PDFs, SVG, CSV                 |

A page that reads the row renders the results and documents with its first HTML.
Only the grids and files are fetched afterwards.

The worker asks `POST .../uploads` for the names of its object outputs. The
answer has one PUT URL per output on the Worker itself, with the lease token in
the query, plus the content type, content encoding and expiry. Binary, JSON and
text outputs get `Content-Encoding: gzip`; the worker compresses them before the
PUT and R2 stores the header with the object. The PUT needs `Content-Length`,
because R2 accepts a stream only of known length, and is refused with 411
without it.

### Complete

`POST .../complete` carries the list of output names and the documents, and for
a wave job the calculation and the arrival times. The Worker checks that every
listed output belongs to the job's kind, that every required output of that kind
is listed (for a wave job: input, runtime, calculation, both arrival-time files;
for a flood job: the grid, its header and the summary), that the documents are
exactly the listed document outputs, and that R2 holds every listed object. A
missing piece answers 422 and the job stays `running`. When all hold, one batch
adds the outputs and documents to the run, stores a wave job's result on the
run, marks the job `completed` and clears its lease. The worker then removes its
workspace.

## Trust

A worker's results reach users without a person checking them, so the site
checks two things: what a worker runs, and what it returns.

### Signed images

The release workflow bakes the commit into the image as `TSDHN_REVISION`, and
the worker sends it with every claim. After it signs a master or tag build, the
workflow's `register-release` job posts the image digest to `POST /api/releases`
with the job's GitHub OIDC token. The site accepts only a token from
`release.yml` in this repository, on master or a version tag, and records the
token's own commit; the request cannot name another.

A claim also names the `protocol` the image speaks. The site answers 426 with
the reason when it is below `MIN_PROTOCOL` in
[`schema/job.ts`](../apps/web/src/lib/schema/job.ts). In production
(`REQUIRE_RELEASE=1`), it answers the same way when the revision is missing or
not registered. The worker logs the reason and asks again after 30 seconds,
doubling up to 10 minutes. A worker run from a checkout sets `TSDHN_REVISION` to
a registered commit by hand.

A claim the site accepts, with a job or without one, is answered with the newest
registered commit in the `x-tsdhn-release` header. A worker set up from the site
exits between jobs when that commit is not its own, or when its claim is
refused, and its host
[starts the new image](deploy.md#how-a-worker-host-updates).

The revision is a statement, not a proof: a machine can send any commit. It
keeps stale and home-made builds off honest machines. The recompute below
catches a dishonest result.

### Recompute

A worker enrolled from `/admin` (no `owner_id`) is ours and verifies. A machine
lent from `/machines`, an admin's included, is sampled: its first 3 completed
wave jobs, then every 10th. When a sampled wave job completes, the site queues a
copy of its run's input, without the flood, marked `check_of` the original. Only
our workers claim a check; a lent machine never gets one.

When the check's wave job completes, the site compares it with the original's:
the calculation, the arrival times, the list of wave outputs and every wave
document except `runtime`. Numbers agree within 1e-3 of the larger value. Grids
and files in R2 are not compared; the arrival times and documents derive from
them. The verdict lands on the original run, shown as "Coincide" or "No
coincide" on `/admin`. A mismatch also withdraws the lent machine's approval, so
it gets no run until an admin approves it again.

## Failure and recovery

A worker reports a failure with `POST .../fail`, naming the error type and
whether the error is transient. The step comes from the job's last progress. The
worker counts `TransientInfraError` as transient: a network or storage error, a
5xx from the Worker, or a workspace still held by an earlier attempt. A
transient failure with attempts left goes back to `queued` with a backoff of 15,
then 30 seconds. Any other failure, or a transient one on the third attempt,
marks the job `failed`. Invalid input, missing model files and failed scientific
steps fail at once, because repeating them does not change the result. A job
that fails for good also fails the run's other unfinished jobs, since nothing
would use their result. A running one loses its lease, so its worker gets 409 on
its next heartbeat and stops.

The run's page shows "Simulation failed at step 'X' (Type)", or "Simulation
failed (Type)" before the first step. The worker's message and traceback carry
server paths, so they go to the job's history, which only an admin sees.

A worker that is told to stop, as each deploy does, calls `POST .../release`.
The job goes back to `queued` at once and the attempt does not count, so deploys
cannot use up the attempts of a job that can take over an hour. The worker waits
5 seconds for the answer, within the 10 that Docker gives a container to stop.

A worker that dies stops heartbeating, and its lease lapses after at most 120
seconds. The next claim takes the job over with the attempt that follows, or
fails it with "Simulation stopped without reporting a result" when all three
attempts are spent.

### History

The `job` row keeps its latest attempt only. `job_event` keeps every change:
`claimed`, `step`, `completed`, `released`, `retried`, `failed`, `lapsed` and
`stopped`, each with its time, attempt, worker, worker revision and step.
`retried` and `failed` also carry the error type, message and traceback.
[`events.ts`](../apps/web/src/lib/server/jobs/events.ts) writes an event in the
same batch as the change it describes, so a call refused for a lost lease leaves
no event. Deleting a run deletes its history. An admin reads it on
`/admin/runs/{run_id}`, linked from the run's id in the list on `/admin`.

### Workspace

The engine runs each job in `TSDHN_JOBS_DIR/{job_id}` on the worker host, so the
wave and flood jobs of one run never share a workspace. The tsunami solver and
the coast flood save their state there, so a retry on the same host continues
where they stopped and reruns only the short stages. See
[Pipeline](pipeline.md#resume-behavior). A retry that another host claims finds
no checkpoint and starts over.

`TSDHN_JOBS_DIR/{job_id}` and its sibling `.lock` file are one unit. The lock is
an operating system `flock`, so the kernel releases it when the holding process
dies. An attempt takes the lock before it reads checkpoints or writes the
workspace, and holds it through the upload.

The simulation runs in its own process, started by
[`kernel.py`](../packages/services/tsdhn_services/worker/kernel.py). It sends
each progress step to the worker over a pipe and waits for the reply. When the
attempt stops (the job is cancelled, the lease is lost, or the worker shuts
down), the worker terminates that process and reaps it before it releases the
lock, so no checkpoint write outlives the attempt. The process also dies with
the worker. A process that exits before it sends a result fails the attempt with
the transient error `KernelExited`. A replacement that finds the lock held fails
with a transient error and retries after its backoff.

The worker removes a workspace when its job completes. It keeps the workspace of
a failed or replaced job for a retry, and an hourly sweep removes any workspace
untouched for 24 hours whose lock is free. `flock` protects one host; workers on
different hosts that share a network volume are not covered.

## Download

The browser asks `/simulations/{id}/outputs/{name}`. The Worker checks the
session and that the run belongs to the user and lists the name. A result or
document is answered from the row. An object streams from R2 as stored: a
gzipped object keeps its `Content-Encoding`, and the browser decodes it. Outputs
never change once listed, so the answer may be cached privately for an hour.

## Expired outputs

A run keeps its files for 90 days after it started. An R2 lifecycle rule deletes
objects under `simulations/` after 90 days. The row stays: its parameters,
calculation, arrival times and documents remain.

For an expired run the page replaces the file list with a notice that the files
were deleted on that date. A download answers 410 Gone. An output name the run
never had is still 404.
