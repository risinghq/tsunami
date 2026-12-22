# Forecasts

The `quakes` service also runs the tsunami forecast on its own for every large
earthquake near the sea that IGP or USGS reports. Anyone can read the result in
the web app on the event pages under `/events`. A forecast is not an official
warning: DHN issues tsunami alerts for Peru, and every forecast page says so.

## The poll

Each quake poll ends with a forecast poll
([`quakes/forecasts.py`](../packages/services/tsdhn_services/quakes/forecasts.py)).
It reads two catalogues: the USGS event feed and the IGP quakes the Worker
already holds. It keeps the earthquakes of the last three days that meet every
threshold:

| Threshold | Value                                                          |
| --------- | -------------------------------------------------------------- |
| Magnitude | 6.5 or more                                                    |
| Depth     | 100 km or less                                                 |
| Coast     | Under the sea, or within 50 km of a sea cell of the ETOPO grid |
| Domain    | Epicentre inside the forecast domain                           |

The 50 km is about the rupture length of a magnitude 7, so a coastal epicentre
can still lift the sea floor. The coast test reads the bathymetry grid the image
ships
([`quakes/coast.py`](../packages/services/tsdhn_services/quakes/coast.py)); land
below sea level counts as sea.

When both catalogues report one earthquake (origins 90 seconds apart and
epicentres 150 km apart at most, the rule the event pages use), the USGS record
wins. Going newest first:

1. An earthquake with no forecast is queued. A USGS earthquake keys its forecast
   by the USGS id, an IGP one by `igp` and its number.
2. A forecast that used the provisional fault is queued again, under the same
   key, once USGS lists the earthquake with a moment tensor. An IGP forecast
   moves to the USGS fault this way.
3. A forecast that failed on an earlier release is queued again, once per
   release, since the new one may have fixed the cause.
4. Any other earthquake is left alone.

Each forecast records its `trigger`: the catalogue that reported it, the
magnitude, the depth and the distance to the sea in kilometres (0 under the
sea). The event page and the Atom feed say why the forecast ran. Forecasts from
before the trigger have none.

Then the poll follows every forecast whose run has not finished. It records a
completed run's outputs and a failed run's `error`.

The fault plane comes from USGS's preferred moment tensor (the one with the
largest `preferredWeight`), using the nodal plane with the smaller dip. Until
USGS publishes a tensor, the job uses the plane of the mecfoc table, as a
simulation submitted with no mechanism does. Each later run of an event replaces
the one before.

If USGS or the Worker does not answer, the poll stops and the next one starts
again.

`tsdhn-quakes INSTANT` runs one forecast poll as at that ISO instant and exits.
It replays a past earthquake through the live rules:

```sh
docker exec tsdhn-prod-quakes-1 tsdhn-quakes 2024-06-28T06:00:00Z
```

## Jobs

A forecast is an ordinary `forecast`-model run, submitted to `POST /api/jobs`
with `COMPUTE_API_TOKEN`, so it waits in the same queue as a member's simulation
and runs on any worker. Its `simulation_id` is a UUIDv5 of
`{event}/{fault}/{revision}`, where `fault` is `table` or `usgs` and `revision`
is the service's `TSDHN_REVISION`. A repeated poll asks for the same id, and the
Worker answers with the run it already holds. A refused submission is listed as
failed, with the Worker's answer as its `error`.

A forecast run's row has no owner, so it appears in no member's list.

## Storage

| Where                      | Content                                                                |
| -------------------------- | ---------------------------------------------------------------------- |
| D1 `forecast`              | Each forecast's summary, with the run's calculation and travel times   |
| `forecasts/{event}/{name}` | A copy of each of the completed run's large outputs (grids, PDFs, SVG) |

A run's own outputs under `simulations/` expire after 90 days
([Jobs](jobs.md#expired-outputs)); the copies do not. The service sends each
change of the summary to `PUT /api/forecasts/{event}`, where `event` is the
forecast's key. The first summary that reports the run completed makes the
Worker copy the run's large outputs in R2 before it stores the summary, so the
Worker never lists a file it has not copied. The service holds no storage
credentials.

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
view shows why the forecast ran, the fault and, once the job completes, the
forecast map, the station records, the first-wave arrivals and the source
parameters. An open page reloads every 30 seconds until the job finishes. Both
pages and their files are public. The preview server
(`bun --filter web serve:preview`) serves three synthetic forecasts: one
completed with a USGS fault, one running and one failed.
