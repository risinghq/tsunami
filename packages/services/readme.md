# tsdhn-services

`tsdhn-services` holds the two services that run outside Cloudflare, on the
simulation hosts:

- `tsdhn-worker` claims runs from the site's worker routes, runs the shared
  `tsdhn` engine and uploads the outputs through the same routes
  ([Jobs](../../docs/jobs.md)).
- `tsdhn-quakes` maps every earthquake IGP's accelerometers record, publishes
  the maps to the site and queues forecasts through the site's service routes
  ([Quakes](../../docs/quakes.md), [Forecasts](../../docs/forecasts.md)).

Neither holds a database or bucket credential: both reach the site over HTTPS.
[Deploy](../../docs/deploy.md) states the settings and how a host runs them.

## Run it

From the repository root, serve the site with `mise run dev:web` and start the
worker against it with `mise run worker`.
[Deploy](../../docs/deploy.md#local-development) states the enrollment step.

## Tests

```sh
mise run test:py
```
