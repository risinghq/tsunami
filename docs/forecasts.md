# Forecasts

The `quakes` service also runs the tsunami forecast on its own for every large
offshore earthquake that USGS lists. Anyone can read the result in the web app
on the event pages under `/events`. A forecast is not an official warning: DHN
issues tsunami alerts for Peru, and every forecast page says so.

## The poll

Each quake poll ends with a forecast poll (`api/forecasts.py`). It asks the USGS
event feed for the earthquakes of magnitude 7 or more in the last three days,
and keeps those that USGS flags as oceanic (`tsunami=1`) and whose epicentre
lies inside the forecast domain. Going newest first:

1. An event with no forecast is queued.
2. An event whose forecast used the provisional fault is queued again once USGS
   publishes a moment tensor.
3. Any other event is left alone.

Then the poll follows every forecast whose run has not finished. It records a
completed run's outputs and a failed run's `error`.

The fault plane comes from USGS's preferred moment tensor (the one with the
largest `preferredWeight`), using the nodal plane with the smaller dip. Until
USGS publishes a tensor, the job uses the plane of the mecfoc table, as a
simulation submitted with no mechanism does. So an event runs at most twice, and
the second run replaces the first.

If USGS or the Worker does not answer, the poll stops and the next one starts
again.

## Jobs

A forecast is an ordinary `forecast`-model run, submitted to `POST /api/jobs`
with `COMPUTE_API_TOKEN`, so it waits in the same queue as a member's simulation
and runs on any worker. Its `simulation_id` is a UUIDv5 of `{event}/{fault}`,
where `fault` is `table` or `usgs`. A repeated poll asks for the same id, and
the Worker answers with the run it already holds. A refused submission is listed
as failed, with the Worker's answer as its `error`.

A forecast run's row has no owner, so it appears in no member's list.

## Storage

| Where                      | Content                                                                |
| -------------------------- | ---------------------------------------------------------------------- |
| D1 `forecast`              | Each forecast's summary, with the run's calculation and travel times   |
| `forecasts/{event}/{name}` | A copy of each of the completed run's large outputs (grids, PDFs, SVG) |

A run's own outputs under `simulations/` expire after 90 days
([Jobs](jobs.md#expired-outputs)); the copies do not. The service sends each
change of the summary to `PUT /api/forecasts/{event}`, where `event` is the USGS
event id. The first summary that reports the run completed makes the Worker copy
the run's large outputs in R2 before it stores the summary, so the Worker never
lists a file it has not copied. The service holds no storage credentials.

## API

| Route                        | Answer                                             |
| ---------------------------- | -------------------------------------------------- |
| `POST /api/jobs`             | Queues a forecast run, or answers the existing one |
| `GET /api/jobs/{id}`         | The run's state, progress and results              |
| `GET /api/jobs/{id}/outputs` | Each output's name, file name and type             |
| `GET /api/forecasts`         | Every summary, newest origin first                 |
| `PUT /api/forecasts/{event}` | Stores a summary; 204                              |

Each route needs `COMPUTE_API_TOKEN` as a bearer token. The public pages read D1
and R2 directly.

## Web pages

`/events` lists each forecast with its status beside the quakes
([Quakes](quakes.md#web-pages) has the join rule). On `/events/{id}` the Tsunami
view shows the fault and, once the job completes, the forecast map, the station
records, the first-wave arrivals and the source parameters. An open page reloads
every 30 seconds until the job finishes. Both pages and their files are public.
The preview server (`bun --filter web serve:preview`) serves three synthetic
forecasts: one completed with a USGS fault, one running and one failed.
