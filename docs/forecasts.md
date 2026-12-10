# Forecasts

The `quakes` service also runs the tsunami forecast on its own for every large
offshore earthquake that USGS lists. Anyone can read the result in the web app
under `/forecasts`. A forecast is not an official warning: DHN issues tsunami
alerts for Peru, and every forecast page says so.

## The poll

Each quake poll ends with a forecast poll (`api/forecasts.py`). It asks the USGS
event feed for the earthquakes of magnitude 7 or more in the last three days,
and keeps those that USGS flags as oceanic (`tsunami=1`) and whose epicentre
lies inside the forecast domain. Going newest first:

1. An event with no forecast is queued.
2. An event whose forecast used the provisional fault is queued again once USGS
   publishes a moment tensor.
3. Any other event is left alone.

Then the poll follows every forecast whose job has not finished. It copies a
completed job's outputs to the forecast and records a failed job's `error`.

The fault plane comes from USGS's preferred moment tensor (the one with the
largest `preferredWeight`), using the nodal plane with the smaller dip. Until
USGS publishes a tensor, the job uses the plane of the mecfoc table, as a
simulation submitted with no mechanism does. So an event runs at most twice, and
the second run replaces the first.

If USGS or the compute API does not answer, the poll stops and the next one
starts again.

## Jobs

A forecast is an ordinary `forecast`-model job, submitted through the compute
API with `COMPUTE_API_TOKEN`, so it waits in the same queue as a member's
simulation and runs on any worker. Its `simulation_id` is a UUIDv5 of
`{event}/{fault}`, where `fault` is `table` or `usgs`. A repeated poll asks for
the same id, and the API answers with the job it already holds. A refused
submission is listed as failed, with the API's answer as its `error`.

The jobs live only in `compute.jobs`, with no row in the web app's
`simulations`, so they appear in no member's list.

## Storage

| Where                      | Content                                                                |
| -------------------------- | ---------------------------------------------------------------------- |
| `compute.forecasts`        | Each forecast's summary, with the job's calculation and travel times   |
| `forecasts/{event}/{name}` | A copy of each of the completed job's large outputs (grids, PDFs, SVG) |

A job's own outputs under `simulations/` expire with retention; the copies do
not. The service copies the outputs first, then sends the summary to
`PUT /api/v1/forecasts/{event}`, so the API never lists a missing file. `event`
is the USGS event id.

## API

| Route                                        | Answer                                                 |
| -------------------------------------------- | ------------------------------------------------------ |
| `GET /api/v1/forecasts`                      | `ForecastList`, every summary, newest origin first     |
| `GET /api/v1/forecasts/{event}`              | `ForecastSummary`, or 404 for an unknown event         |
| `PUT /api/v1/forecasts/{event}`              | Stores a `ForecastSummary`; 204                        |
| `GET /api/v1/forecasts/{event}/files/{name}` | A small file from the database, or 307 to a signed URL |

Each route needs the API token. The web app proxies them, as it does the quake
routes.

## Web pages

`/forecasts` lists the forecasts with their status, newest first, and reloads
every minute. `/forecasts/{event}` shows the event, its fault, and, once the job
completes, the forecast map, the station records, the first-wave arrivals and
the source parameters. An open page reloads every 30 seconds until the job
finishes. Both pages and their files are public. The preview server
(`bun --filter web serve:preview`) serves three synthetic forecasts: one
completed with a USGS fault, one running and one failed.
