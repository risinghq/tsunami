# Quakes

The `quakes` service maps the shaking of every earthquake that IGP's
accelerometer network records. Researchers and DHN operators read the maps in
the web app under `/quakes`. The science is in the
[strong-motion section](../packages/tsunami/readme.md#shaking-maps) of the
`tsunami` package. The same service runs the tsunami forecast of large offshore
earthquakes; see [Forecasts](forecasts.md).

## The poll

Every `TSDHN_QUAKE_POLL_SECONDS` (300 by default) the service asks
[ACELDAT](https://www.igp.gob.pe/servicios/aceldat-peru/) for the year's events,
and also for last year's events during the first three days of January. It goes
newest first:

1. An event the compute API does not list is mapped.
2. IGP adds records to an event over the hours after it. An event younger than
   three days is mapped again when IGP lists a different number of stations for
   it.
3. Any other event is left alone.

To map an event, the service downloads each listed station's record, maps PGA
and PSA at 0.3, 1 and 3 s, and publishes the map before it moves to the next
event. A map that cannot be made is still listed, with no files and an `error`
that gives the reason. If ACELDAT fails to answer, the poll stops, and the next
poll starts again from the newest event.

IGP's permission covers values derived from its records, not the records
themselves. The service deletes each record once it has read it, and it
publishes only the maps and each station's observed and predicted values.

## Storage

A map is stored like a simulation's results: small files in the database, large
ones in the bucket.

| Where                        | Content                                             |
| ---------------------------- | --------------------------------------------------- |
| `compute.quakes`             | Each event's summary and its JSON and GeoJSON files |
| `quakes/{number}/{name}.u16` | Each grid's body, gzipped                           |

The service has no database access. It uploads an event's grids first, then
sends the summary and the small files to `PUT /api/v1/quakes/{number}`, so the
API never lists a grid that is missing. Output retention deletes only under
`simulations/`, so quake maps never expire.

An event's `files` hold, for each of `pga`, `psa0.3`, `psa1` and `psa3`, the
grid `{name}.json` and `{name}.u16`, its uncertainty `{name}-sigma.json` and
`{name}-sigma.u16`, and the stations `{name}.geojson`. PGA adds the intensity
grid `mmi.json` and `mmi.u16` and the map metadata `map.json`. A grid is a JSON
header with a `.u16` body, the format of a simulation's grids.

## API

| Route                                      | Answer                                                                   |
| ------------------------------------------ | ------------------------------------------------------------------------ |
| `GET /api/v1/quakes`                       | `QuakeList`, every summary, newest origin first                          |
| `GET /api/v1/quakes/{number}`              | `QuakeDetail`, the summary and its small files; 404 for an unknown event |
| `PUT /api/v1/quakes/{number}`              | Stores a `QuakeDetail`; 204                                              |
| `GET /api/v1/quakes/{number}/files/{name}` | A small file from the database, or 307 to a signed URL for a grid body   |

Like every compute route, these need the API token. The web app proxies the
files, as it does a job's outputs.

## Web pages

`/quakes` lists the events, newest first. `/quakes/{number}` shows one event:
its largest intensity and PGA, a map with one layer per grid, and each station's
recorded and predicted value. A failed map shows its `error` and the epicentre.
Both pages and their files are public and sit in the `(site)` route group with
the landing page. `/quakes/feed.xml` is an Atom feed of the newest 50 events,
which the list page advertises in its head. Simulations sit in the `(app)` route
group, whose layout sends a signed-out visitor to sign in. The preview server
(`bun --filter web serve:preview`) serves three synthetic events, one of them
failed.

## Data use

IGP and CISMID allowed the site to republish values derived from their
strong-motion records. The site does not republish the raw records or their PDF
reports. Every quake page cites the source network and links to ACELDAT
(`QuakeSource.svelte`), and so does the feed, in `<rights>` and in each entry. A
new data source, such as CISMID's REDACIS, adds its own citation there before
its events appear.

## Health

The service touches `TSDHN_QUAKE_HEARTBEAT_FILE` between events and after each
poll. The Compose health check treats a file older than the poll interval plus
20 minutes as a stuck poll.
