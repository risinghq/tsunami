# Deploy

The site is a Cloudflare Worker. It keeps users, sessions, simulations and their
run queue in D1, and run outputs, forecast copies and quake maps in R2
([Architecture](architecture.md#system)). Simulations run on hosts outside
Cloudflare: each runs the worker in Docker Compose and claims runs over the
site's HTTPS worker routes. The simulation host also runs the quakes service. No
host holds user data or a database or bucket credential.

[Local development](#local-development) covers a run on one machine.
[Web Worker](#web-worker) covers the site, [Simulation host](#simulation-host)
the host that deploys itself from master, and
[Add a worker host](#add-a-worker-host) more machines that run simulations.

## Settings

The worker and quakes services read these environment variables. Defaults apply
when a variable is unset.

| Variable                       | Default                                 | Meaning                                                                                  |
| ------------------------------ | --------------------------------------- | ---------------------------------------------------------------------------------------- |
| `TSDHN_WORKER_API_URL`         | none (required by the worker)           | Base URL of the worker routes, `https://SITE/api/worker/`                                |
| `TSDHN_ENROLLMENT_CODE`        | empty                                   | One-time code a worker trades for its token on first start                               |
| `TSDHN_WORKER_NAME`            | the host name                           | Name a worker enrolls under                                                              |
| `TSDHN_WORKER_CREDENTIAL_FILE` | `/var/lib/tsdhn/worker-credential.json` | File that keeps a worker's token                                                         |
| `TSDHN_WORKER_CONCURRENCY`     | `1`                                     | Jobs a worker runs at once                                                               |
| `TSDHN_WORKER_KINDS`           | `wave`                                  | Kinds of job the worker claims: `wave`, `flood` or `wave,flood` ([Claim](jobs.md#claim)) |
| `TSDHN_WORKER_HEARTBEAT_FILE`  | empty                                   | File the worker touches while the site's worker routes answer                            |
| `TSDHN_REVISION`               | set by the release build                | Commit the worker reports on each claim ([Trust](jobs.md#trust))                         |
| `TSDHN_JOBS_DIR`               | `jobs`                                  | Directory that holds one workspace per job                                               |
| `TSDHN_NUMBA_THREADS`          | all visible CPUs                        | Threads for the solver                                                                   |
| `TSDHN_QUAKE_POLL_SECONDS`     | `300`                                   | Seconds between two [quake](quakes.md) polls of ACELDAT                                  |
| `TSDHN_QUAKE_HEARTBEAT_FILE`   | empty                                   | File the quakes service touches between events and after each poll                       |
| `TSDHN_SITE_URL`               | empty, required by the quakes service   | Site the quakes service publishes its [maps](quakes.md) to                               |
| `TSDHN_COMPUTE_URL`            | empty, required by the quakes service   | The site's `/api`, through which the quakes service stores [forecasts](forecasts.md)     |
| `COMPUTE_API_TOKEN`            | none (required by the quakes service)   | Bearer token of the site's compute routes                                                |
| `TSDHN_LOG_LEVEL`              | `INFO`                                  | Log level                                                                                |

The run queue's lease, retry limits and output expiry live in the Worker;
[Jobs](jobs.md) states them, and what a user sees once a run's outputs have
expired.

## Local development

Install the pinned tools, create `.env` with a generated service token, and
serve the site:

```sh
mise install
mise run init:env
mise run dev:web
```

`dev:web` applies the web migrations to a local D1 database and serves the site
at <http://localhost:5173> on local D1 and R2 until you stop it. Open `/signup`
to create a local account with an email and a password of at least 8 characters.
Local accounts do not need email verification.

To run simulations, issue an enrollment code on the local `/admin`, put it in
`TSDHN_ENROLLMENT_CODE` in `.env` and start the worker in a second terminal:

```sh
mise run worker
```

The worker keeps its token and workspaces under `.tsdhn/`. The local data is
disposable. Reset it by deleting the local D1 and R2 state and the worker's
directory:

```sh
rm -rf apps/web/.cloudflare/state .tsdhn
```

## Web Worker

The site is the `tsunami` Worker, built from `apps/web`. It renders the pages,
serves the worker routes and the compute routes, and streams every download from
R2. Workers and the quakes service reach it over HTTPS; it calls nothing on the
hosts.

[`apps/web/cloudflare.config.ts`](../apps/web/cloudflare.config.ts) declares the
domain and the bindings: the D1 database `tsunami`, the R2 bucket `FILES`, the
mail sender and the rate limit of the estimate. Both the address and `ORIGIN`
are in that file. The Worker compares `ORIGIN` with the `Origin` header of every
form post and refuses a post from any other host.

These are secrets of the Worker:

| Secret                                     | Value                                                   |
| ------------------------------------------ | ------------------------------------------------------- |
| `COMPUTE_API_TOKEN`                        | The same token as in `prod.env`                         |
| `BETTER_AUTH_SECRET`                       | Signs the sessions; a new value signs everyone out      |
| `GOOGLE_CLIENT_ID`, `GOOGLE_CLIENT_SECRET` | Optional. Google OAuth web client for sign-in           |
| `GITHUB_CLIENT_ID`, `GITHUB_CLIENT_SECRET` | Optional. GitHub OAuth App for sign-in                  |
| `ADMIN_EMAILS`                             | Optional. Comma-separated emails that may open `/admin` |

A merge to master that changes the web app deploys it: the
[Deploy web](../.github/workflows/deploy-web.yml) workflow applies the database
migrations, builds, deploys and checks `/health`. It authenticates with the
organization's `CLOUDFLARE_API_TOKEN` and `CLOUDFLARE_ACCOUNT_ID` secrets. The
old Worker serves until the deploy lands, so a migration must leave it working.
A manual run of the workflow redeploys master.

The same steps run by hand from a checkout of master with the `risinghq` cf
profile:

```sh
mise run web:deploy
```

To set secrets, deploy the same build again with a file of `NAME=value` lines:
`bun --filter web deploy:worker --secrets-file FILE`. The Worker and the hosts
deploy apart, so a change to the worker routes that a running worker cannot read
is made in two releases.

A sign-in provider appears only when both of its values are set. Register
`https://tsunami.rising.sh/api/auth/callback/google` and `.../callback/github`
as the callback URLs. A Google or GitHub sign-in whose email the provider
verified joins the account made with a password for that email. The password
email was never verified, so the join removes the password and signs out its
sessions; from then on the user signs in with the provider. A provider that
reports the email unverified does not join.

`/admin` shows the workers, the queue and the recent jobs. It opens for a
signed-in user whose email is in `ADMIN_EMAILS` and is verified, so an admin
signs in with Google or GitHub. Anyone else gets a 404.

Password recovery mail goes through Cloudflare Email Sending, from the one
address the `EMAIL` binding allows.

### Object storage on R2

Run outputs live in the [Cloudflare R2](https://developers.cloudflare.com/r2/)
bucket `tsdhn-results`, which the Worker binds as `FILES`. Workers upload
through the site and browsers download through it, so neither holds a bucket
key. An R2 lifecycle rule deletes objects under `simulations/` 90 days after
they were written ([Jobs](jobs.md#expired-outputs)).

### Backups

The data lives on Cloudflare, so no host runs a backup.
[D1 Time Travel](https://developers.cloudflare.com/d1/reference/time-travel/)
restores the `tsunami` database to any minute of the last 30 days. From
`apps/web`, with the database ID of `db:migrate:remote` in its `package.json`:

```sh
cf --profile risinghq d1 time-travel restore <database-id> --timestamp <ISO 8601 time> --dry-run
cf --profile risinghq d1 time-travel restore <database-id> --timestamp <ISO 8601 time>
```

R2 keeps no older versions of an object. Every output can be computed again from
the simulation's input in D1, so a lost file costs a rerun, not data.

## Simulation host

[`deploy/compose.prod.yml`](../deploy/compose.prod.yml) runs three services on
one host. It builds nothing: it pulls the image you name.

| Service  | Does                                                                        |
| -------- | --------------------------------------------------------------------------- |
| `worker` | Claims wave jobs like the worker of any other host                          |
| `floods` | Claims only flood jobs, and gives the CPU up to the other services          |
| `quakes` | Maps IGP's accelerometer records and queues forecasts ([Quakes](quakes.md)) |

`floods` uses the credential that `worker` enrolls for, so the site sees one
worker. The services only make outbound requests: all of them to the site, and
`quakes` also to IGP's ACELDAT and the USGS event feed. No service publishes a
port.

### Images

The release workflow publishes `tsdhn-api` to GHCR. Each master build is tagged
`sha-<short commit>`. The package is public, so a host pulls it without a login.
The image runs `tsdhn-worker` by default; the quakes service runs `tsdhn-quakes`
from the same image.

`API_IMAGE` is a full image reference with no default. It lives in
`/srv/tsdhn/images.env`, not in the env file:
[`deploy/deploy.sh`](../deploy/deploy.sh) writes it, pinned by digest, for the
commit it deploys. Print the digest of a tag:

```sh
docker buildx imagetools inspect ghcr.io/risinghq/tsdhn-api:<tag>
```

### Forecast bathymetry

The forecast model reads `model/bathy/pacific-etopo-60s.nc`: NOAA ETOPO 2022 60
arc-second bedrock elevation, cropped to 130°E to 62°W and 60°S to 65°N by
`tsunami.domain.crop`. At 150 MB it is kept out of git, as the asset of the
[`data-pacific-etopo-60s`](https://github.com/risinghq/tsunami/releases/tag/data-pacific-etopo-60s)
release, whose tag does not start the release workflow. The image adds it with
its SHA-256, so a changed file fails the build. On a host that runs the worker
outside the image, `mise run model:bathy` downloads and checks it. A legacy job
does not read it.

To replace it, publish the new crop under a new `data-` tag and change the URL
and checksum in `deploy/api.Dockerfile` and `mise.toml` together.

### Flood coasts

A run that floods a coast reads the coast's elevation from
`model/coasts/{coast}.h5`, which
[`tsunami.inundation coast`](inundation.md#prepared-coasts) writes. The four
files are the assets of the
[`data-flood-coasts`](https://github.com/risinghq/tsunami/releases/tag/data-flood-coasts)
release, whose notes carry the credits their licences ask for. They reach the
image and a checkout the same way as the bathymetry; the task is
`mise run model:coasts`.

A new coast needs an entry in `tsdhn/data/coasts.json` and its file in a new
`data-` release.

### Host layout

The stack runs as the system user `tsdhn-deploy`, from a clone that only that
user changes. The clone's `HEAD` is the commit that runs.

| Path                    | Holds                                          | Owner and mode                         |
| ----------------------- | ---------------------------------------------- | -------------------------------------- |
| `/etc/tsdhn/prod.env`   | Settings and the service token                 | `root:tsdhn-deploy`, 640               |
| `/srv/tsdhn/repo`       | Clone of the repository at the deployed commit | `tsdhn-deploy`                         |
| `/srv/tsdhn/images.env` | The image reference, pinned by digest          | `tsdhn-deploy`, written by `deploy.sh` |

`tsdhn-deploy` is in the `docker` group, which is root on the host in all but
name, so it reads the env file without `sudo`. It has no login shell: nothing
logs in as it, and only the deploy timer and `sudo -u` run its commands
([Deploys](#deploys)). Create the user and the clone once:

```sh
sudo useradd --system --home-dir /srv/tsdhn --create-home \
  --shell /usr/sbin/nologin --groups docker tsdhn-deploy
sudo -u tsdhn-deploy git clone https://github.com/risinghq/tsunami.git /srv/tsdhn/repo
```

[`deploy/prod-compose`](../deploy/prod-compose) runs `docker compose` with the
env file, `images.env` and `compose.prod.yml`. Run every command by hand through
it:

```sh
alias tsdhn-prod='sudo -u tsdhn-deploy /srv/tsdhn/repo/deploy/prod-compose'
```

Compose stops with the name of any missing required value.

### Configure

Create the env file from `.env.example` with a generated service token:

```sh
sudo install -d -m 750 -g tsdhn-deploy /etc/tsdhn
sudo /srv/tsdhn/repo/scripts/env-init.sh /etc/tsdhn/prod.env
sudo chgrp tsdhn-deploy /etc/tsdhn/prod.env && sudo chmod 640 /etc/tsdhn/prod.env
sudo "$EDITOR" /etc/tsdhn/prod.env
```

Set the Worker's `COMPUTE_API_TOKEN` secret to the generated token, and paste a
code from `/admin` into `TSDHN_ENROLLMENT_CODE`. `TSDHN_SITE_URL` defaults to
`https://tsunami.rising.sh`.

The worker enrolls like the worker of any other host
([Set up the worker host](#set-up-the-worker-host), step 4): on its first start
it trades `TSDHN_ENROLLMENT_CODE` for a token, which it keeps in the
`worker-credential` volume. Clear the code once `tsdhn-prod logs worker` shows
`enrolled as worker NAME`.

### Start, update and stop

A merge to master deploys itself ([Deploys](#deploys)). Start the stack the
first time, or deploy a master commit by hand, with the same script:

```sh
sudo -u tsdhn-deploy /srv/tsdhn/repo/deploy/deploy.sh <full commit sha>
tsdhn-prod ps
```

After a change to the env file, apply it with `tsdhn-prod up -d`. Stop the stack
and keep its volumes:

```sh
tsdhn-prod down
```

Add `-v` to delete the volumes too: the worker's token and its workspaces.

### Deploys

The simulation host deploys itself. Nothing outside it can start a deploy: CI
holds no credential for the host, and the host accepts no connection for
deploys. A systemd timer runs [`deploy/pull-deploy`](../deploy/pull-deploy) as
`tsdhn-deploy` every two minutes:

```text
tsdhn-deploy.timer -> pull-deploy
  -> git fetch origin master; walk the commits after HEAD, newest first
  -> first commit whose tsdhn-api:sha-<short> image exists
  -> deploy.sh <commit>
```

The registry is the release record. The release workflow tags a master commit's
image `sha-<short commit>` only after its smoke test passed
([Release](release.md#dry-run)). A commit that changes only documentation or the
web app builds no image and is never deployed; the next released commit carries
it.

[`deploy/deploy.sh`](../deploy/deploy.sh) runs from the clone of the
[host layout](#host-layout). It refuses a commit that is not on master, does
nothing for a commit older than the clone's `HEAD`, and then:

1. pulls the `sha-<short>` image, reads its digest and checks with cosign that
   the release workflow on master signed the digest for this commit;
2. copies `images.env` to `images.env.previous`;
3. checks out the commit, writes the digest to `images.env` and runs
   `up -d --wait --remove-orphans`.

A failure in step 3 restores the previous `images.env` and checkout and starts
the stack again. The host keeps no user data, so a rollback has nothing else to
restore. To undo a bad merge, revert it on master; the revert deploys like any
merge.

A deploy that failed after the switch exits 3. `pull-deploy` then writes the
commit to `/srv/tsdhn/failed` and does not try it again; the next released
commit deploys as usual. A deploy that failed before the switch, such as a
registry outage, changed nothing and is retried on the next run.

One deploy runs at a time. `deploy.sh` holds a lock on `/srv/tsdhn/deploy.lock`
while it runs, and a second deploy exits 75 without touching the stack. Two
deploys at once would each roll back the other's containers. `pull-deploy` reads
75 as "try again on the next run", so a deploy started by hand never leaves a
commit in `/srv/tsdhn/failed` because the timer fired at the same time.

The signature check means a write to the registry alone cannot deploy an image.
The image must come from `release.yml` running on master or a version tag for
the same commit, which GitHub's OIDC identity in the Sigstore certificate
proves.

Worker hosts are not deployed: each keeps the `API_IMAGE` of its worker env
([Add a worker host](#add-a-worker-host)).

#### Install the deploy timer

Set up the [host layout](#host-layout) and start the stack once by hand
([Start, update and stop](#start-update-and-stop)). Then install the units from
the clone:

```sh
sudo install -m 644 /srv/tsdhn/repo/deploy/systemd/tsdhn-deploy.service \
  /srv/tsdhn/repo/deploy/systemd/tsdhn-deploy.timer /etc/systemd/system/
sudo systemctl daemon-reload
sudo systemctl enable --now tsdhn-deploy.timer
```

Read what each run did with `journalctl -u tsdhn-deploy`. To deploy a commit
that rolled back once its cause is fixed, delete `/srv/tsdhn/failed`.

### Health checks

| Service  | Check                                                         |
| -------- | ------------------------------------------------------------- |
| `worker` | Heartbeat file touched less than 60 seconds ago               |
| `quakes` | Heartbeat file touched within a poll interval plus 20 minutes |

[Architecture](architecture.md#health-signals) defines what each signal means,
including the states of the worker's heartbeat file.

## Add a worker host

Any number of worker hosts run only the worker, at the institutions that lend
the compute. A worker host pulls the image that the simulation host runs, claims
runs over the site's HTTPS worker routes and uploads its outputs through them.
It holds no database or bucket credential, opens no port and needs no private
network: only outbound HTTPS to the site. It keeps no data that the site needs.

The signal to add a host is the age of the oldest queued run. `/admin` shows it
under **En cola** as "El más antiguo espera". A simulation takes about 13
minutes ([Reference run](#reference-run)), so a wait that stays above that means
every worker is busy: add a host.

### Lend a machine from the site

Any signed-in user can lend a machine from `/machines` (**Aportar un equipo** in
the account menu). The page asks who lends it and shows a `docker run` command
that holds a one-time enrollment code. The machine needs Docker on Linux x86_64,
or Docker Desktop on Windows, and outbound HTTPS. Running the command enrolls
the machine, keeps its token in the `tsdhn-credential` volume and restarts it
with Docker.

A machine lent by a user who is not an admin waits for approval. It is listed on
`/admin` under **Equipos de cálculo** as "Pendiente de aprobación", and it gets
no run until an admin selects **Aprobar**. An admin's own code enrolls an
approved machine. A user holds at most 3 unused codes and can remove their
machines from `/machines` with **Retirar**, which revokes the token.

The command runs the `tsdhn-api:master` image, which every master build moves.
`/machines` also shows the update command: pull the image, remove the container
and run it again without the code, since the worker reuses the token in its
volume. The site gives runs only to an image the release workflow registered,
and recomputes a sample of a lent machine's runs on a host of ours
([Trust](jobs.md#trust)).

### Issue an enrollment code

An institution's server runs the worker under Compose instead, as below. On
`/admin`, under **Equipos de cálculo**, select **Conectar equipo**, enter the
institution that runs the host and select **Crear comando**. The page shows the
code inside a `docker run` command, once. The code lets one worker enroll and
expires in 7 days.

### Prepare the worker env

Generate the worker env on the simulation host:

```sh
sudo /srv/tsdhn/repo/scripts/env-init.sh --worker worker.env
```

It writes `API_IMAGE` from `/srv/tsdhn/images.env`, so the simulation host must
have run a deploy first, and `TSDHN_WORKER_API_URL` from the site,
`https://tsunami.rising.sh` unless `--site URL` names another. It carries no
secret. Hand it and [`deploy/compose.worker.yml`](../deploy/compose.worker.yml)
of the same release to whoever runs the worker host, with the enrollment code.

### Set up the worker host

1. Install Docker Engine with the Compose plugin from
   [docs.docker.com](https://docs.docker.com/engine/install/).
2. Put the env at `/etc/tsdhn/worker.env` with mode 600 and the Compose file at
   `/etc/tsdhn/compose.worker.yml`.
3. In `/etc/tsdhn/worker.env`, paste the code and set the size of the host:

   | Variable                   | Value                                           |
   | -------------------------- | ----------------------------------------------- |
   | `TSDHN_ENROLLMENT_CODE`    | The code from `/admin`                          |
   | `TSDHN_WORKER_CONCURRENCY` | Simulations this host runs at once, `1` default |
   | `TSDHN_NUMBA_THREADS`      | CPUs divided by the concurrency, rounded down   |
   | `TSDHN_WORKER_NAME`        | Name on `/admin`, the host name by default      |

   A host with 16 CPUs that runs 2 simulations sets `TSDHN_NUMBA_THREADS=8`.
   Each simulation peaks near 0.8 GiB of memory
   ([Reference run](#reference-run)). An empty `TSDHN_NUMBA_THREADS` lets one
   simulation use every CPU, which suits a concurrency of 1.

4. Start the worker and check it:

   ```sh
   alias tsdhn-worker='sudo docker compose --env-file /etc/tsdhn/worker.env -f /etc/tsdhn/compose.worker.yml'
   tsdhn-worker pull
   tsdhn-worker up -d --wait
   tsdhn-worker logs worker
   ```

   On the first start the worker trades the code for its own token, keeps the
   token in the `credential` volume and logs
   `enrolled as worker NAME for INSTITUTION`. Later starts reuse the token and
   ignore the code, so clear `TSDHN_ENROLLMENT_CODE` once the host has enrolled.
   A worker whose code is unknown, used or expired logs that the site refused it
   and exits: ask for a new code.

   `ps` shows `healthy` once the worker has touched its heartbeat file in the
   last 60 seconds. The worker touches it after every claim, which waits at most
   20 seconds for a job, and while it runs one. Compose stops with the name of
   any required value that the env file lacks.

5. On `/admin`, the host is listed under **Equipos de cálculo** with the time it
   was last seen.

No worker runs a retention pass: the bucket's lifecycle rule deletes expired
outputs ([Object storage on R2](#object-storage-on-r2)).

A deploy moves only the simulation host. After each one, copy the `API_IMAGE`
line of `/srv/tsdhn/images.env` into every worker env, then run `pull` and
`up -d` on each worker host.

### Checkpoints stay on the host

A running job writes checkpoints to the `jobs-data` volume of the host that runs
it. They are not uploaded. A job that moves to another host starts over from the
first step. A deploy stops the workers, which give their jobs back; the new
containers claim them and continue from the checkpoints. A workspace left by a
job the host lost is deleted after 24 hours.

### Remove a worker host

Stop it:

```sh
tsdhn-worker down -v
```

`-v` deletes the token and the workspaces. The worker gives back a job it was
running, and another worker starts it over. A host that loses power or network
gives nothing back: its job stays leased until 120 seconds after the last
heartbeat, and the take-over counts as one of its three attempts.

To end a host you do not control, select **Revocar** next to it on `/admin`. Its
next call is refused: the worker logs that its token was revoked and exits, and
Docker restarts it into the same refusal until the host runs
`tsdhn-worker down`. A job it held goes to another worker when the lease ends.
To bring the host back, issue a new code: a revoked token never works again.

## Reference run

One legacy simulation on an 8-CPU, 30 GB host: Mw 8.0, depth 25 km, latitude
-12, longitude -77.5, 2026-10-16 12:00 UTC.

| Measure                                 | Value                                             |
| --------------------------------------- | ------------------------------------------------- |
| `up -d` with images present, to healthy | 58 s                                              |
| Queued to finished                      | 12 min 40 s (the worker started 2 s after submit) |
| Peak memory, worker                     | 554 MiB (`docker stats`), 809 MiB cgroup peak     |
| Outputs                                 | 8 files, 1,862,755 bytes                          |

| Output              | Type | Bytes     |
| ------------------- | ---- | --------- |
| `max_height_map`    | PDF  | 1,061,493 |
| `arrival_time_map`  | PDF  | 717,296   |
| `mareogram`         | SVG  | 80,469    |
| `calculation`       | JSON | 1,019     |
| `travel_times_json` | JSON | 1,285     |
| `travel_times_csv`  | CSV  | 689       |
| `runtime`           | JSON | 408       |
| `input`             | JSON | 96        |
