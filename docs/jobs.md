# Jobs

A simulation is one row in the D1 `simulation` table. That row is the queue
entry, the record a researcher sees and the lease a worker holds. A worker on a
simulation host claims it over HTTPS, runs the engine, uploads the files to R2
and reports the result. This page follows a run through those stages and states
the rules that keep them consistent. [Architecture](architecture.md) says which
component owns what.

The queue lives in `apps/web/src/lib/server/jobs/runs.ts`. The worker routes are
in `worker-api.ts` beside it, and the Python side is
`packages/api/api/remote_worker.py`.

## States

| State       | Meaning                                                      |
| ----------- | ------------------------------------------------------------ |
| `queued`    | The run waits for a worker, or for its retry backoff.        |
| `running`   | A worker holds a lease on the run and is running the engine. |
| `completed` | The outputs were uploaded and the result is stored.          |
| `failed`    | The run cannot continue.                                     |

## Submit

A signed-in researcher submits the form. The Worker validates it, creates the
run ID and inserts a `queued` row with `available_at` set to now. The browser
opens `/simulations/{id}`. The model is `legacy` (the pipeline and its reports)
or `forecast` (grids and station records,
[Pipeline](pipeline.md#forecast-model)). The input of a `forecast` run may name
a `flood`: a coast and the elevation model of its land. The run then floods that
coast after the forecast ([Inundation](inundation.md)), which takes over an
hour.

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
used its three attempts. It then takes the oldest `queued` run whose
`available_at` has passed, or a `running` run whose lease lapsed with attempts
left.

The claim says in `floods` which runs the worker takes: `none` (the default)
skips the runs that flood a coast, `only` takes nothing else, and `also` takes
every run. The simulation host runs one worker of each of the first two kinds
under one credential, so a flood never holds up a forecast. The site reads
`floods` from our own workers only. A lent machine gets no flood, because its
[recompute](#recompute) would cost over an hour.

A claim writes a new `lease_token`, raises `attempt` by one, sets the lease to
expire in 120 seconds and keeps the first `started_at`. The worker gets the run
ID, lease token, attempt, lease length, model and input.

### Lease

Every call a worker makes about a run carries its lease token. The Worker
accepts it only while the row is `running` under that worker and token. Any
other call gets 409, "This worker no longer holds the job; stop running it", and
the worker stops without reporting. A run taken over after a lapsed lease
therefore cannot be completed or failed by the attempt it replaced.

The worker heartbeats every quarter of the lease, and each heartbeat sets the
lease to expire 120 seconds later. A missed beat is not retried; the next one
renews the lease, so a lease survives a few lost beats.

### Progress

The engine reports its step, step index and total, and once known the
calculation and arrival times. A long step also reports the fraction of it that
is done. `POST .../progress` stores the fields it was given and leaves the
others alone; a new step clears the fraction. The simulation page polls
`/simulations/{id}/status` every 2 seconds until the run finishes. A failed poll
retries after 5 seconds, doubling up to a minute, and gives up after six
failures.

### Outputs

[`packages/tsdhn/tsdhn/data/outputs.json`](../packages/tsdhn/tsdhn/data/outputs.json)
lists every output. The engine and the site both read it. Each output has one
storage:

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

`POST .../complete` carries the calculation, the arrival times, the list of
output names and the documents. The Worker checks that every required output is
listed (input, runtime, calculation, both arrival-time files), that the
documents are exactly the listed document outputs, and that R2 holds every
listed object. A missing piece answers 422 and the run stays `running`. When all
hold, one update marks the run `completed`, stores the result and clears the
lease. The worker then removes its workspace.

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

In production (`REQUIRE_RELEASE=1`), a claim whose revision is missing or not
registered answers 426 with the reason. The worker logs it and asks again after
30 seconds, doubling up to 10 minutes, so a machine on an old image idles until
its owner updates it. A worker run from a checkout sets `TSDHN_REVISION` to a
registered commit by hand.

The revision is a statement, not a proof: a machine can send any commit. It
keeps stale and home-made builds off honest machines. The recompute below
catches a dishonest result.

### Recompute

A worker enrolled from `/admin` (no `owner_id`) is ours and verifies. A machine
lent from `/machines`, an admin's included, is sampled: its first 3 completed
runs, then every 10th. When a sampled run completes, the site queues a copy of
its input marked `check_of` the original. Only our workers claim a check; a lent
machine never gets one.

When the check completes, the site compares it with the original: the
calculation, the arrival times, the list of outputs and every document except
`runtime`. Numbers agree within 1e-3 of the larger value. Grids and files in R2
are not compared; the arrival times and documents derive from them. The verdict
lands on the original run, shown as "Coincide" or "No coincide" on `/admin`. A
mismatch also withdraws the lent machine's approval, so it gets no run until an
admin approves it again.

## Failure and recovery

A worker reports a failure with `POST .../fail`, naming the error type and
whether the error is transient. The step comes from the row's last progress. The
worker counts `TransientInfraError` as transient: a network or storage error, a
5xx from the Worker, or a workspace still held by an earlier attempt. A
transient failure with attempts left goes back to `queued` with a backoff of 15,
then 30 seconds. Any other failure, or a transient one on the third attempt,
marks the run `failed`. Invalid input, missing model files and failed scientific
steps fail at once, because repeating them does not change the result.

The page shows "Simulation failed at step 'X' (Type)", or "Simulation failed
(Type)" before the first step. The worker's message is never shown, since it
carries server paths.

A worker that is told to stop, as each deploy does, calls `POST .../release`.
The run goes back to `queued` at once and the attempt does not count, so deploys
cannot use up the attempts of a run that takes over an hour. The worker waits 5
seconds for the answer, within the 10 that Docker gives a container to stop.

A worker that dies stops heartbeating, and its lease lapses after at most 120
seconds. The next claim takes the run over with the attempt that follows, or
fails it with "Simulation stopped without reporting a result" when all three
attempts are spent.

### Workspace

The engine runs in `TSDHN_JOBS_DIR/{simulation_id}` on the worker host. The
tsunami solver and the coast flood save their state there, so a retry on the
same host continues where they stopped and reruns only the short stages. See
[Pipeline](pipeline.md#resume-behavior). A retry that another host claims finds
no checkpoint and starts over.

`TSDHN_JOBS_DIR/{simulation_id}` and its sibling `.lock` file are one unit. The
lock is an operating system `flock`, so the kernel releases it when the holding
process dies. An attempt takes the lock before it reads checkpoints or writes
the workspace, and holds it through the upload. The simulation runs on a thread
that cannot be stopped on demand, so a replaced attempt can keep running for a
while. Its writes to the Worker are refused by the lease, and the lock keeps the
replacement from reading checkpoints the old thread is still writing. A
replacement that finds the lock held fails with a transient error and retries
after its backoff.

The worker removes a workspace when its run completes. It keeps the workspace of
a failed or replaced run for a retry, and an hourly sweep removes any workspace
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
