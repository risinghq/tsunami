# Deploy

The web app is a Cloudflare Worker. The API, the worker, PostgreSQL and RustFS
run in Docker Compose: a local stack for development
([`docker-compose.yml`](../docker-compose.yml)) and a production stack
([`deploy/compose.prod.yml`](../deploy/compose.prod.yml)). Named volumes hold
PostgreSQL data, object storage data and worker workspaces. Both stacks pin the
same RustFS image version.

[Local stack](#local-stack) covers development. [Production](#production) covers
the stack that runs behind a Cloudflare Tunnel, and [Web Worker](#web-worker)
the site in front of it. [Add a worker host](#add-a-worker-host) covers more
machines that run simulations.

## Settings

The API, worker and quakes services read these environment variables. Defaults
apply when a variable is unset.

| Variable                                                            | Default                                          | Meaning                                                                                       |
| ------------------------------------------------------------------- | ------------------------------------------------ | --------------------------------------------------------------------------------------------- |
| `COMPUTE_DATABASE_URL`                                              | `postgresql://tsdhn:tsdhn@localhost:5432/tsdhn`  | Schema-owner URL, used for migrations and provisioning                                        |
| `COMPUTE_RUNTIME_DATABASE_URL`                                      | `COMPUTE_DATABASE_URL`                           | Passwordless URL that runtime roles connect through                                           |
| `TSDHN_PG_PORT`                                                     | `5432`                                           | Port in the default `COMPUTE_DATABASE_URL`                                                    |
| `COMPUTE_QUEUE`, `COMPUTE_QUEUE_SCHEMA`                             | `simulations`, `task_queue`                      | Queue name and the schema pgjob owns                                                          |
| `COMPUTE_PRODUCER_ROLE`, `_WORKER_ROLE`, `_PURGER_ROLE`             | `tsdhn_producer`, `tsdhn_worker`, `tsdhn_purger` | Runtime role names                                                                            |
| `COMPUTE_PRODUCER_PASSWORD`, `_WORKER_PASSWORD`, `_PURGER_PASSWORD` | none (required)                                  | Runtime role passwords                                                                        |
| `TSDHN_DB_POOL_MIN_SIZE`, `TSDHN_DB_POOL_MAX_SIZE`                  | `0`, `10`                                        | Connection pool bounds                                                                        |
| `TSDHN_JOBS_DIR`                                                    | `jobs`                                           | Directory that holds one workspace per simulation                                             |
| `TSDHN_WORKER_CONCURRENCY`                                          | `1`                                              | Simulations a worker runs at once                                                             |
| `TSDHN_WORKER_LEASE_SECONDS`                                        | `60`                                             | Queue lease length                                                                            |
| `TSDHN_WORKER_ID`                                                   | empty                                            | Worker name in queue records                                                                  |
| `TSDHN_WORKER_HEARTBEAT_FILE`                                       | empty                                            | File the worker touches every 10 seconds while the database answers                           |
| `TSDHN_WORKER_MODE`                                                 | `direct`                                         | `remote` runs jobs through the API's worker routes                                            |
| `TSDHN_WORKER_API_URL`                                              | none (required when remote)                      | Base URL of the worker routes, `https://SITE/api/worker`                                      |
| `TSDHN_ENROLLMENT_CODE`                                             | empty                                            | One-time code a remote worker trades for its token on first start                             |
| `TSDHN_WORKER_NAME`                                                 | the host name                                    | Name a remote worker enrolls under                                                            |
| `TSDHN_WORKER_CREDENTIAL_FILE`                                      | `/var/lib/tsdhn/worker-credential.json`          | File that keeps a remote worker's token                                                       |
| `TSDHN_NUMBA_THREADS`                                               | all visible CPUs                                 | Threads for the solver                                                                        |
| `TSDHN_QUAKE_POLL_SECONDS`                                          | `300`                                            | Seconds between two [quake](quakes.md) polls of ACELDAT                                       |
| `TSDHN_QUAKE_HEARTBEAT_FILE`                                        | empty                                            | File the quakes service touches between events and after each poll                            |
| `TSDHN_COMPUTE_URL`                                                 | empty, required by the quakes service            | Compute API the quakes service stores [maps](quakes.md) and [forecasts](forecasts.md) through |
| `TSDHN_LOG_LEVEL`                                                   | `INFO`                                           | Log level                                                                                     |
| `TSDHN_S3_ENDPOINT`                                                 | `localhost:9000`                                 | S3 address the API and the worker use, and the one upload URLs name                           |
| `TSDHN_S3_DOWNLOAD_ENDPOINT`                                        | `TSDHN_S3_ENDPOINT`                              | S3 address download URLs name, when their reader reaches the store at another one             |
| `TSDHN_S3_ACCESS_KEY`, `TSDHN_S3_SECRET_KEY`                        | `tsdhn-local`, `tsdhn-local-secret`              | S3 credentials                                                                                |
| `TSDHN_S3_BUCKET`, `TSDHN_S3_SECURE`                                | `tsdhn-results`, `false`                         | Bucket name and TLS                                                                           |
| `TSDHN_S3_REGION`                                                   | `us-east-1`                                      | Region that signs download URLs; `auto` for Cloudflare R2                                     |
| `TSDHN_RETENTION_ENABLED`                                           | `true`                                           | `false` turns off the output expiry and queue purge on this host                              |
| `TSDHN_OUTPUT_URL_TTL_SECONDS`                                      | `900`                                            | Lifetime of a download URL                                                                    |
| `TSDHN_OUTPUT_RETENTION_DAYS`                                       | `90`                                             | Days a completed job keeps its output files; `0` keeps them                                   |
| `TSDHN_SSE_MAX_DURATION_SECONDS`                                    | `1800`                                           | Longest progress stream                                                                       |
| `COMPUTE_API_TOKEN`                                                 | none (required)                                  | Bearer token for every route except health and version                                        |
| `TSDHN_ALLOWED_ORIGINS`                                             | empty                                            | Comma-separated origins that may call the API directly                                        |
| `TSDHN_HOST`, `TSDHN_PORT`                                          | `127.0.0.1`, `8000`                              | Address `tsdhn-api` listens on                                                                |

Retry limits, the 24 hour workspace lifetime and the seven day queue retention
are fixed in the code. [Jobs](jobs.md) states them, and what a user sees when
the output retention has deleted a job's files.

Downloads follow the signed URL the API returns. For an https store such as
[Cloudflare R2](#object-storage-on-r2), the web app redirects the browser to it,
and the bucket needs the CORS rule in that section. For the RustFS of the local
stack (plain http) the development server fetches the file and relays it, so
`TSDHN_S3_DOWNLOAD_ENDPOINT` names the port the stack publishes. The deployed
Worker reaches the API and nothing else on the host, so production needs an
https store.

## Local stack

The local stack builds its images, runs over the Podman socket and publishes the
RustFS console.

### Configure

Create the local environment before you start the stack (also done by `dev`):

```sh
mise run init:env
```

`env-init` refuses to overwrite an existing `.env`, generates the eight required
secrets and writes the file with mode 600: the compute API token, the PostgreSQL
password, the three queue-role passwords, the two object storage keys and the
backup password. The local stack ignores the PostgreSQL password and uses a
fixed one, and does not run backups. See [Database](database.md#compute-roles)
for the roles.

The example uses queue `simulations` in schema `task_queue`. Compose sets the
runtime database endpoint and the S3 endpoints for its containers itself.

### Start

Install the pinned tools, start the local stack, then run the web app against
it:

```sh
mise install
mise run dev
mise run dev:web
```

`dev` creates `.env` when it is missing, checks the Podman socket, builds local
images, starts every service in detached mode, applies migrations and waits for
the API's health check. It prints the addresses when they are ready. `dev:web`
applies the web migrations to a local D1 database and runs the development
server until you stop it. Open `/signup` to create a local account with an email
and a password of at least 8 characters. Local accounts do not need email
verification.

| Address                          | Service                 |
| -------------------------------- | ----------------------- |
| <http://localhost:5173>          | Web app (`dev:web`)     |
| <http://localhost:8000/api-docs> | Compute API, OpenAPI UI |
| <http://localhost:9001>          | RustFS storage console  |

The compute API serves its routes under `/api/v1`. The health and version routes
are public. The other routes need `COMPUTE_API_TOKEN`.

### Inspect and stop

Follow the service logs:

```sh
mise run dev:logs
```

Show each container's state and configured health status:

```sh
mise run dev:status
```

Stop the containers and keep the named volumes:

```sh
mise run dev:down
```

`dev:down` keeps the named volumes. The databases and storage are disposable, so
wipe the containers, network and volumes when resetting the stack, and the web
app's local D1 with them. The command uses the same engine socket setup as the
mise tasks:

```sh
. scripts/dev-engine.sh && docker compose down -v
rm -rf apps/web/.cloudflare/state
```

## Production

[`deploy/compose.prod.yml`](../deploy/compose.prod.yml) runs the stack on one
host: the main host. It builds nothing: it pulls the API and backup images you
name. The Cloudflare Tunnel connects the API to the [web Worker](#web-worker).
The only traffic that leaves the host besides the tunnel is the daily backup to
an S3-compatible bucket ([Backup and restore](#backup-and-restore)), the quakes
service's polls and the traffic to the object store.
[Add a worker host](#add-a-worker-host) runs simulations on more machines.

### Networks and ports

| Network   | Members                                                    | Reach                                                           |
| --------- | ---------------------------------------------------------- | --------------------------------------------------------------- |
| `backend` | PostgreSQL, storage, API, worker, quakes and one-shot jobs | Internal: no route to the internet                              |
| `edge`    | API and `cloudflared`                                      | Outbound to Cloudflare                                          |
| `offsite` | API, worker, quakes, `backup` and `restore`                | Outbound to object storage, ACELDAT, USGS and the backup bucket |

Members of `backend` reach each other and nothing else. The API also joins
`edge`, so `cloudflared` reaches it and no other service. The tunnel has no
public hostname: the web Worker reaches the API only through a Workers VPC
service, and the API still asks for its token. The API and the worker join
`offsite` to reach an external object store, and the quakes service joins it to
reach IGP's ACELDAT and the USGS event feed as well. The backup services join
`backend` to read PostgreSQL and storage and `offsite` to reach the bucket.

No service publishes a port, and the RustFS console is off. Check the API from
the host with `tsdhn-prod exec api curl`. The web Worker proxies the progress
stream and the routes worker hosts call, so the API needs no public address.

### Images

The release workflow publishes `tsdhn-api` and `tsdhn-backup` to GHCR. Each
master build is tagged `sha-<short commit>`. The packages are public, so a host
pulls them without a login.

`API_IMAGE` and `BACKUP_IMAGE` are full image references with no default. They
live in `/srv/tsdhn/images.env`, not in the env file:
[`deploy/deploy.sh`](../deploy/deploy.sh) writes them, pinned by digest, for the
commit it deploys. Print the digest of a tag:

```sh
docker buildx imagetools inspect ghcr.io/risinghq/tsdhn-api:<tag>
```

### Forecast bathymetry

The forecast model reads `model/bathy/pacific-etopo-60s.nc`: NOAA ETOPO 2022 60
arc-second bedrock elevation, cropped to 130°E to 62°W and 60°S to 65°N by
`tsunami.domain.crop`. At 150 MB it is kept out of git, as the asset of the
[`data-pacific-etopo-60s`](https://github.com/risinghq/tsunami/releases/tag/data-pacific-etopo-60s)
release, whose tag does not start the release workflow. The API image adds it
with its SHA-256, so a changed file fails the build. On a host that runs the
worker outside the image, `mise run model:bathy` downloads and checks it. A
legacy job does not read it.

To replace it, publish the new crop under a new `data-` tag and change the URL
and checksum in `deploy/api.Dockerfile` and `mise.toml` together.

### Host layout

The stack runs as the system user `tsdhn-deploy`, from a clone that only that
user changes. The clone's `HEAD` is the commit that runs.

| Path                    | Holds                                          | Owner and mode                         |
| ----------------------- | ---------------------------------------------- | -------------------------------------- |
| `/etc/tsdhn/prod.env`   | Settings and secrets                           | `root:tsdhn-deploy`, 640               |
| `/srv/tsdhn/repo`       | Clone of the repository at the deployed commit | `tsdhn-deploy`                         |
| `/srv/tsdhn/images.env` | The two image references, pinned by digest     | `tsdhn-deploy`, written by `deploy.sh` |
| `/srv/tsdhn/backups`    | Database dumps taken before each deploy        | `tsdhn-deploy`, 700                    |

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
env file, `images.env`, `compose.prod.yml` and the overlays that
`TSDHN_COMPOSE_OVERLAYS` names. Run every command by hand through it:

```sh
alias tsdhn-prod='sudo -u tsdhn-deploy /srv/tsdhn/repo/deploy/prod-compose'
```

Compose stops with the name of any missing required value.

### Configure

Create the env file from `.env.example` with generated secrets:

```sh
sudo install -d -m 750 -g tsdhn-deploy /etc/tsdhn
sudo /srv/tsdhn/repo/scripts/env-init.sh /etc/tsdhn/prod.env
sudo chgrp tsdhn-deploy /etc/tsdhn/prod.env && sudo chmod 640 /etc/tsdhn/prod.env
sudo "$EDITOR" /etc/tsdhn/prod.env
```

Edit these values in the production section and above it:

| Variable                  | Value                                                              |
| ------------------------- | ------------------------------------------------------------------ |
| `ORIGIN`                  | `https://tsunami.rising.sh`                                        |
| `TUNNEL_TOKEN`            | Token of the Cloudflare tunnel                                     |
| `TSDHN_COMPOSE_OVERLAYS`  | Overlays in `deploy/`: `external-storage`                          |
| `BACKUP_REPOSITORY`       | restic repository on the bucket, `s3:https://HOST/BUCKET[/PREFIX]` |
| `BACKUP_S3_ACCESS_KEY`    | Access key of the bucket, not of the storage service               |
| `BACKUP_S3_SECRET_KEY`    | Secret key of the bucket                                           |
| `BACKUP_INTERVAL_SECONDS` | Seconds between backups, `86400` by default                        |

The deploy checks the site at `ORIGIN`, and the env of a
[worker host](#prepare-the-worker-env) names it.

`env-init` generates `BACKUP_PASSWORD`, which encrypts every backup.
[Backup and restore](#backup-and-restore) says how to keep it. The worker reads
`TSDHN_OUTPUT_RETENTION_DAYS` from the same file ([Settings](#settings)).

### Web Worker

The site is the `tsunami` Worker, built from `apps/web`. It renders the pages,
keeps users, sessions and simulation records in D1, and asks the compute API for
everything else:

```text
browser -> tsunami Worker -> tsdhn-api VPC service -> tsdhn tunnel -> api:8000
```

The tunnel has no public hostname. `cloudflared` joins the `edge` network, where
`api` resolves, and the VPC service reaches that container through it.

[`apps/web/cloudflare.config.ts`](../apps/web/cloudflare.config.ts) declares the
domain and the bindings: the D1 database `tsunami`, the VPC service, the mail
sender and the rate limit of the estimate. Both the address and `ORIGIN` are in
that file. The Worker compares `ORIGIN` with the `Origin` header of every form
post and refuses a post from any other host.

These are secrets of the Worker:

| Secret                                     | Value                                                   |
| ------------------------------------------ | ------------------------------------------------------- |
| `COMPUTE_API_TOKEN`                        | The same token as in `prod.env`                         |
| `BETTER_AUTH_SECRET`                       | Signs the sessions; a new value signs everyone out      |
| `GOOGLE_CLIENT_ID`, `GOOGLE_CLIENT_SECRET` | Optional. Google OAuth web client for sign-in           |
| `GITHUB_CLIENT_ID`, `GITHUB_CLIENT_SECRET` | Optional. GitHub OAuth App for sign-in                  |
| `ADMIN_EMAILS`                             | Optional. Comma-separated emails that may open `/admin` |

Deploy from a checkout of master with the `risinghq` cf profile. The task
applies the database migrations, then builds and deploys:

```sh
mise run web:deploy
```

To set secrets, deploy the same build again with a file of `NAME=value` lines:
`bun --filter web deploy:worker --secrets-file FILE`. The Worker and the stack
deploy apart, so a change to the API that the running Worker cannot read is made
in two releases.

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

The progress stream stays open for up to `TSDHN_SSE_MAX_DURATION_SECONDS`
(1800). The API sends a `: keepalive` comment every 20 seconds, and the Worker
relays the stream with `Content-Type: text/event-stream`.

Cloudflare can still end a long-lived connection. Its documentation says that
stopping `cloudflared`, which an update or a configuration change does, drops
requests in flight, and that a proxied connection can be interrupted at
Cloudflare. A stream cut this way ends before the job does. The page shows the
job's state when it is reloaded. Quick Tunnels do not support server-sent
events, so use a named tunnel.

### Start, update and stop

A merge to master deploys itself ([Deploys](#deploys)). Start the stack the
first time, or deploy a master commit by hand, with the same script:

```sh
sudo -u tsdhn-deploy /srv/tsdhn/repo/deploy/deploy.sh <full commit sha>
tsdhn-prod ps
```

`up` waits for each dependency: PostgreSQL and the bundled storage are healthy,
the migrations have completed, the API is healthy, then `cloudflared`. After a
change to the env file, apply it with `tsdhn-prod up -d`. Stop the stack and
keep its volumes:

```sh
tsdhn-prod down
```

Add `-v` to delete the volumes too.

### Deploys

The main host deploys itself. Nothing outside it can start a deploy: CI holds no
credential for the host, and the host accepts no connection for deploys. A
systemd timer runs [`deploy/pull-deploy`](../deploy/pull-deploy) as
`tsdhn-deploy` every two minutes:

```text
tsdhn-deploy.timer -> pull-deploy
  -> git fetch origin master; walk the commits after HEAD, newest first
  -> first commit whose tsdhn-backup:sha-<short> image exists
  -> deploy.sh <commit>
```

The registry is the release record. The release workflow tags a master commit's
images `sha-<short commit>` only after they passed the compose smoke, and it
promotes `tsdhn-backup` last, so a commit whose backup tag exists has both
images ([Release](release.md#dry-run)). A commit that changes only documentation
builds no images and is never deployed; the next released commit carries it.

[`deploy/deploy.sh`](../deploy/deploy.sh) runs from the clone of the
[host layout](#host-layout). It refuses a commit that is not on master, does
nothing for a commit older than the clone's `HEAD`, and then:

1. pulls the two `sha-<short>` images, reads their digests and checks with
   cosign that the release workflow on master signed each digest for this
   commit;
2. dumps the database to `/srv/tsdhn/backups/tsdhn-prod-pre-<short>.dump` and
   keeps the newest 20 dumps;
3. copies `images.env` to `images.env.previous`;
4. checks out the commit, writes the digests to `images.env` and runs
   `up -d --wait --remove-orphans`;
5. reads `$ORIGIN/quakes`, a public page that answers 200 only when the Worker
   got its data through the tunnel, the API and the database.

A failure in step 4 or 5 restores the previous `images.env` and checkout and
starts the stack again, if the schema is the one from before step 4. Migrations
do not run backwards, and the previous release cannot run on a schema it does
not know. So when the new release migrated the schema, the deploy keeps the new
release running and leaves the failure to fix. To go back past a migration,
restore the dump from step 2 with `pg_restore --clean`. To undo a bad merge,
revert it on master; the revert deploys like any merge. The first deploy on a
host, with no `images.env` yet, skips steps 2 and 3.

A deploy that failed after the switch exits 3, rolled back or not. `pull-deploy`
then writes the commit to `/srv/tsdhn/failed` and does not try it again; the
next released commit deploys as usual. A deploy that failed before the switch,
such as a registry outage, changed nothing and is retried on the next run.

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

| Service       | Check                                                         |
| ------------- | ------------------------------------------------------------- |
| `postgres`    | `pg_isready`                                                  |
| `storage`     | `GET /health` (bundled storage only)                          |
| `api`         | `GET /api/v1/health` returns 200                              |
| `worker`      | Heartbeat file touched less than 60 seconds ago               |
| `quakes`      | Heartbeat file touched within a poll interval plus 20 minutes |
| `cloudflared` | `cloudflared tunnel ready` reports a connection to Cloudflare |
| `backup`      | Last successful backup less than two intervals ago            |

[Architecture](architecture.md#health-signals) defines what each signal means,
including the states of the worker's heartbeat file. `backup` reads the time of
its last backup from its staging volume, so a recreated container is healthy
within seconds. On a new host it has one hour to finish its first backup.

### Object storage on R2

Outputs go to the bundled RustFS unless you name an external S3-compatible
store. The site needs one: the [web Worker](#web-worker) cannot reach RustFS, so
downloads work only from a public https store.
[Cloudflare R2](https://developers.cloudflare.com/r2/) is the store to use:
worker hosts upload to it directly through signed URLs, and downloads cost no
egress fee.

1. In the Cloudflare dashboard, open **Storage & databases > R2 > Overview**.
   Create a bucket named `tsdhn-results`.
2. Under **API Tokens**, select **Manage**, then **Create Account API token**.
   Choose the permission **Object Read & Write**, select **Apply to specific
   buckets only** and pick that bucket. Select **Create API Token**.
3. Copy the **Access Key ID** and the **Secret Access Key**. The dashboard shows
   the secret once. Copy the S3 endpoint from the same page. It reads
   `https://<ACCOUNT_ID>.r2.cloudflarestorage.com`.
4. In `/etc/tsdhn/prod.env`, set the keys and the endpoint without `https://`:

   ```sh
   TSDHN_S3_ENDPOINT=<ACCOUNT_ID>.r2.cloudflarestorage.com
   TSDHN_S3_SECURE=true
   TSDHN_S3_REGION=auto
   TSDHN_S3_ACCESS_KEY=<Access Key ID>
   TSDHN_S3_SECRET_KEY=<Secret Access Key>
   ```

5. Add `external-storage` last to `TSDHN_COMPOSE_OVERLAYS` in
   `/etc/tsdhn/prod.env`.
   [`compose.external-storage.yml`](../deploy/compose.external-storage.yml)
   removes the bundled RustFS and every wait for it. Without it the stack still
   starts RustFS next to R2:

   ```sh
   TSDHN_COMPOSE_OVERLAYS="external-storage"
   ```

6. Apply the change and read the health body. `storage_connected` must be
   `true`. `--remove-orphans` stops and removes the old RustFS container; its
   data stays in the `storage-data` volume:

   ```sh
   tsdhn-prod up -d --remove-orphans
   tsdhn-prod exec api curl -fsS http://127.0.0.1:8000/api/v1/health
   ```

7. Let the site read the bucket, since browsers download outputs from it
   directly. Paste this rule into the bucket's **Settings > CORS Policy**:

   ```json
   {
     "rules": [
       {
         "allowed": {
           "origins": ["https://tsunami.rising.sh"],
           "methods": ["GET", "HEAD"],
           "headers": ["*"]
         },
         "exposeHeaders": [
           "Content-Length",
           "Content-Type",
           "Content-Encoding",
           "Content-Disposition"
         ],
         "maxAgeSeconds": 86400
       }
     ]
   }
   ```

   `cf r2 buckets cors get tsdhn-results` prints the rule and
   `cf r2 buckets cors delete tsdhn-results` removes it. Without the rule the
   maps fail to load their grids.

`TSDHN_S3_REGION=auto` is the region R2 signs for. The API signs each download
URL with the endpoint, the region and the secret key, at the start of the hour.
A `curl` of the URL downloads the file for one hour plus
`TSDHN_OUTPUT_URL_TTL_SECONDS`. Grids and GeoJSON are stored gzipped, so use
`curl --compressed` to get them decoded. A key limited to one bucket may not
look the bucket up. The API reads that refusal as "the bucket exists" and any
other failure as "storage is down".

Objects written to RustFS stay in the `storage-data` volume. Copy them into the
new bucket before you switch, or the jobs that list them point at files the new
bucket does not hold.

### Add a worker host

One main host runs the API, PostgreSQL, the backup and the tunnel. Any number of
worker hosts run only the worker, at the institutions that lend the compute. A
worker host pulls the API image that the main host runs, takes jobs over the
site's HTTPS worker routes and uploads outputs to URLs the API signs. It holds
no database or bucket credential, opens no port and needs no private network:
only outbound HTTPS to the site and to the object store. It keeps no data that
the stack needs.

The signal to add a host is the age of the oldest queued job. Read it on the
main host:

```sh
tsdhn-prod exec api curl -fsS http://127.0.0.1:8000/api/v1/health
```

```json
{
  "status": "healthy",
  "timestamp": "2026-10-16T21:35:16.583662+00:00",
  "database_connected": true,
  "storage_connected": true,
  "oldest_queued_age_seconds": 23.0
}
```

`oldest_queued_age_seconds` is how long the job that has waited longest has been
claimable. It is `0.0` when no job waits. It never changes the status. A
simulation takes about 13 minutes ([Reference run](#reference-run)), so an age
that stays above that means every worker is busy: add a host.

#### Prepare the main host

1. Keep the outputs in [R2](#object-storage-on-r2). A worker host uploads to the
   address the API signs, and the bundled RustFS has no address outside the main
   host.
2. On `/admin`, under **Trabajadores remotos**, enter the institution that runs
   the host and select **Crear código**. The page shows the code once. It lets
   one worker enroll and expires in 7 days.

#### Prepare the worker env

Generate the worker env on the main host:

```sh
sudo /srv/tsdhn/repo/scripts/env-init.sh --worker worker.env
```

It writes `API_IMAGE` from `/srv/tsdhn/images.env`, so the main host must have
run a deploy first, and `TSDHN_WORKER_API_URL` from `ORIGIN` in
`/etc/tsdhn/prod.env`. It carries no secret of the main host. Hand it and
[`deploy/compose.worker.yml`](../deploy/compose.worker.yml) of the same release
to whoever runs the worker host, with the enrollment code.

#### Set up the worker host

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
   A worker whose code is unknown, used or expired logs that the API refused it
   and exits: ask for a new code.

   `ps` shows `healthy` once the worker has touched its heartbeat file in the
   last 60 seconds. The worker touches it after every claim, which waits at most
   20 seconds for a job, and while it runs one. Compose stops with the name of
   any required value that the env file lacks.

5. On `/admin`, the host is listed under **Trabajadores remotos** with the time
   it was last seen.

The worker host runs no retention pass. The main host deletes expired outputs
and finished queue rows.

A deploy moves only the main host. After each one, copy the `API_IMAGE` line of
`/srv/tsdhn/images.env` into every worker env, then run `pull` and `up -d` on
each worker host.

#### Checkpoints stay on the host

A running job writes checkpoints to the `jobs-data` volume of the host that runs
it. They are not uploaded. A job that moves to another host starts over from the
first step. A workspace left by a job the host lost is deleted after 24 hours.

#### Remove a worker host

Stop it:

```sh
tsdhn-worker down -v
```

`-v` deletes the token and the workspaces. A job the host was running stays
leased until its lease ends, 120 seconds after the last heartbeat. Then another
worker takes the job and starts it over. Every take-over counts as an attempt,
and a job fails after three.

To end a host you do not control, select **Revocar** next to it on `/admin`. Its
next call is refused: the worker logs that its token was revoked and exits, and
Docker restarts it into the same refusal until the host runs
`tsdhn-worker down`. A job it held goes to another worker when the lease ends.
To bring the host back, issue a new code: a revoked token never works again.

### Backup and restore

The `backup` service runs [`tsdhn-backup`](../deploy/backup/tsdhn-backup) from
the `BACKUP_IMAGE`. Every `BACKUP_INTERVAL_SECONDS` (a day) it:

1. dumps the whole `tsdhn` database with `pg_dump`: `compute.jobs`, the quakes,
   the forecasts and the queue;
2. mirrors the storage bucket, the output files, into its staging volume;
3. writes both to a [restic](https://restic.net) repository in
   `BACKUP_REPOSITORY`, an S3-compatible bucket you own and that is not on this
   host. restic encrypts and authenticates everything with `BACKUP_PASSWORD`
   before it leaves the host;
4. keeps the last 7 daily, 4 weekly and 3 monthly snapshots and prunes the rest;
5. checks the repository's structure and reads one fourteenth of its data, so a
   damaged pack shows up within two weeks.

A finished backup touches `last-backup` in the staging volume. The service reads
it at start and waits until the next backup is due, so a deploy that recreates
the container neither starts a backup nor waits for one. Each backup first
removes stale restic locks: those of a dead process on the service's fixed
hostname, `tsdhn-backup`, and any older than 30 minutes. A backup killed with
its container leaves such a lock, and restic refuses to prune while it remains.

A failed backup is logged, writes no snapshot and is tried again after 15
minutes. That includes a storage service that does not answer or rejects its
keys: the backup fails instead of recording an empty bucket. It also fails when
the storage service answers but the bucket `TSDHN_S3_BUCKET` is not in it,
because the bucket was deleted or the name is wrong. The worker creates the
bucket when it starts, so a healthy stack always has one. The dump comes before
the mirror, so a file uploaded in between is an extra file in the backup and
never a completed job without its files.

The bucket must exist before the first backup, and its keys need to list, read,
write and delete objects in it. `tsdhn-backup` creates the repository itself on
the first run, and stops with a message when it cannot open the repository, for
instance because the bucket is missing or the password is wrong.

`BACKUP_PASSWORD` lives in `/etc/tsdhn/prod.env` and nowhere in the repository.
Keep a second copy somewhere other than this host, such as a password manager.
Without it the backups cannot be read, and losing the host would lose both.

The backup leaves out the `jobs-data` volume, which holds the work directories
and checkpoints of running jobs, so a restored stack cannot resume a job that
was running. It also leaves out `/etc/tsdhn/prod.env`, the tunnel and the
images. The users, sessions and simulation records are in the Worker's D1
database, which
[Time Travel](https://developers.cloudflare.com/d1/reference/time-travel/)
restores to any minute of the last 30 days. A file that the
[output retention](jobs.md#output-retention) deleted stays in the older
snapshots until they rotate out, about three months.

List the snapshots:

```sh
tsdhn-prod --profile restore run --rm --no-deps --entrypoint restic restore snapshots
```

#### Restore

`restore` is a second command of the same image, in the Compose profile
`restore`. It refuses a database that already has the `compute` or `task_queue`
schema, and a bucket that already holds objects, so it cannot overwrite a live
stack. It restores into the database of the stack's own `postgres` service and
the bucket in `TSDHN_S3_*`: the bundled `storage` service, or the external
bucket, which must exist and be empty. To restore into a bucket that holds
leftovers, pass `--wipe-objects` before the snapshot: it deletes every object in
the bucket that the snapshot does not contain.

To rebuild a lost host, install Docker, set up the [host layout](#host-layout),
copy `prod.env` back to `/etc/tsdhn/prod.env` and write `/srv/tsdhn/images.env`
with the two `*_IMAGE` lines of the release to restore. Then start only the two
stores (leave out `storage` for an external bucket). Starting the whole stack
first would let `backup` write an empty snapshot:

```sh
tsdhn-prod pull
tsdhn-prod up -d postgres storage
tsdhn-prod --profile restore run --rm restore restore
tsdhn-prod up -d
```

The restore takes the latest snapshot. Name another with
`restore restore SNAPSHOT_ID`. The last command starts the rest of the stack.
`compute-migrate` creates the queue roles and their grants again, because the
dump carries neither owners nor policies. Each restored job then reads as it
did: status, parameters, arrival times and the output files. A snapshot taken
before the output retention deleted a job's files restores those files, and the
worker's next hourly pass deletes them again.

### Recovery test

A backup counts once it has been restored. Run this on any host that has Docker,
`jq`, the images, `prod.env` and `images.env`:

```sh
sudo /srv/tsdhn/repo/scripts/restore-drill.sh --env-file /etc/tsdhn/prod.env --images /srv/tsdhn/images.env
```

The script starts a second copy of the stack under its own Compose project name,
with its own empty volumes and the bundled storage, even when production uses an
external bucket. It restores the latest backup into the copy, starts the API on
it, and reads the latest completed job through `GET /api/v1/jobs/ID`, the job's
output list and the first output's download. It prints the job and the size of
the file, then removes the copy. The running stack is untouched, and the copy
only reads the backup bucket. A successful run ends like this:

```text
2026-10-16T14:48:58Z restored 1 compute jobs and 9 objects
== job b6e1f5a0-2c1b-4a7c-9c7a-3f7b6a5d9e11
{ "status": "completed", "step": "arrival_map", ... }
== output input: 96 bytes
== restore drill passed
```

`--snapshot ID` tests an older snapshot, and `--keep` leaves the copy running
and prints the command that removes it. The run takes under a minute with the
images present.

[Testing](testing.md#backup-and-restore-test) describes the test that drives the
same commands against throwaway containers.

To check that a worker killed in the middle of a job resumes it, run
[`scripts/e2e/crash_recovery_e2e.sh`](../scripts/e2e/crash_recovery_e2e.sh)
against a running Compose stack, or start the manual workflow
`crash-recovery.yml`, which builds the images and runs it. The script:

1. submits a simulation and waits until the tsunami step has written
   checkpoints;
2. kills the worker with `SIGKILL` and starts it again;
3. waits for the queue to reclaim the expired lease, which raises the job's
   attempt, and for the job to complete rather than fail;
4. looks for `resuming tsunami run from step N` in the worker log, which proves
   that the second attempt continued from a checkpoint;
5. checks the stored outputs.

It also covers the sweep of old work directories and a storage outage during the
upload, which retries instead of failing the job.

### Reference run

One legacy simulation on an 8-CPU, 30 GB host: Mw 8.0, depth 25 km, latitude
-12, longitude -77.5, 2026-10-16 12:00 UTC.

| Measure                                 | Value                                             |
| --------------------------------------- | ------------------------------------------------- |
| `up -d` with images present, to healthy | 58 s                                              |
| Queued to finished                      | 12 min 40 s (the worker started 2 s after submit) |
| Peak memory, worker                     | 554 MiB (`docker stats`), 809 MiB cgroup peak     |
| Peak memory, API, storage, PostgreSQL   | 141, 189 and 91 MiB                               |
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
