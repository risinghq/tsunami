# Tsunami web

`apps/web` is the SvelteKit web app, which runs as a Cloudflare Worker. It
provides authentication, simulation history, the input form, progress pages, and
output downloads.

The Worker keeps accounts, simulations and their run queue in D1, and run
outputs in R2. Simulation hosts claim queued runs through `/api/worker/`, as
[Jobs](../../docs/jobs.md) describes. See
[Architecture](../../docs/architecture.md) for data ownership and
[Deploy](../../docs/deploy.md#web-worker) for production.

## Development

From the repository root, serve the web app on local D1 and R2 at
`http://localhost:5173`:

```sh
mise run install
mise run dev:web
```

A submitted run stays queued until a worker claims it. To run simulations
locally, start a worker in remote mode against
`http://localhost:5173/api/worker/` with an enrollment code from `/admin`, as
[Jobs](../../docs/jobs.md#enroll) describes.

Check the web app alone with:

```sh
bun --filter web typecheck
bun --filter web build
bun --filter web test
```

The tests need no services. Those that read the database run it in memory.

## Preview

`bun --filter web serve:preview` serves the app on local D1 and R2 without a
login step:

```sh
bun --filter web serve:preview
bun --filter web serve:preview --host 100.64.0.1 --port 8080
```

The host defaults to `0.0.0.0` and the port to `5174`, so another machine on the
network, such as a Tailscale peer, reaches the app at `http://<host>:5174`.

The preview signs in the demo user on the first request to any page except
`/login` and `/signup`. Those two pages show the signed-out forms, and
`demo@tsdhn.test` with password `demo-preview` signs in through them.

It holds eight simulations: four completed, two of them on the forecast model
and one of those with a flooded coast, two running, one queued and one failed. A
simulation you submit stays queued, since no worker claims it. Downloads return
small canned files. The data resets on every start.

The map tiles load from the internet, so the map needs a network connection.

The preview ignores `.env` files and passes the app only a few shell variables
such as `PATH` and `HOME`. It refuses to start when your shell sets
`NODE_ENV=production`. [Architecture](../../docs/architecture.md#preview-mode)
describes how it seeds the local database and bucket.

## Database

Web tables are declared in `src/lib/server/db/schema.ts`. Better Auth tables are
generated with:

```sh
bun --filter web auth:schema
```

Generate a migration from the schema and apply it to the local D1 database:

```sh
bun --filter web db:generate
bun --filter web db:migrate:local
```

The local database is in `apps/web/.cloudflare/state`. `mise run dev:web`
applies its migrations at start, and each production deploy applies them before
the Worker changes.

## Server modules

[Architecture](../../docs/architecture.md#where-the-code-is) lists the modules
under `src/lib/server/`. Route handlers check the session and ownership before
they read or write a simulation.
