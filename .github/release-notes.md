tsdhn 0.4.0 is out.

It comes five weeks after 0.3.0 and is the largest release so far: a second
simulation model, and a pipeline that no longer needs GMT, Fortran or the
toolchain images.

The new `tsunami` package models a tsunami from the physics up: earthquake
sources and their seafloor uplift, domains cut from GEBCO, a propagation solver,
Green's functions per gauge, and readers for DART, IOC and NCEI observations.
docs/events.md checks it against Pisco, Maule, Iquique and Illapel. The web app
and the API use it as the `forecast` model, which draws a job's grids and
station records on the result page. A job picks it with `"model": "forecast"`.
`legacy`, the DHN pipeline, stays the default, so existing clients run as
before. The package also computes the fifty-year hazard at the central Peru
ports with stochastic slip, after Davila et al. (2025) (docs/hazard.md), and
floods Chorrillos with GeoClaw (docs/inundation.md).

The legacy pipeline now runs natively. tsdhn-ttt computes travel times in
process, and tidemap draws the report maps in place of GMT. Each step reads the
model in place and hands its values to the next in memory. A job writes the same
three files as before: `maxola.pdf`, `ttt.pdf` and `mareograma.svg`. The
`tsdhn-toolchain` and `tsdhn-dev` images are gone.

The rest is dependency updates and cleanup.

## Breaking changes

- The job steps the API reports carry new names: `uplift`, `propagation`,
  `max_height_map`, `mareogram`, `arrival_times` and `arrival_map`. They were
  the Fortran and MATLAB program names (`deform`, `tsunami`, `maxola`,
  `ttt_max`, `ttt_inverso`, `point_ttt`). A client that matches a step name must
  use the new ones. The web app in this release already does.
- `tsdhn doctor` prints one line about the model data and exits 1 when the data
  is missing. It no longer lists GMT or compiler capabilities, which the
  pipeline does not use.

## Known problems

None known.

## Upgrade

Command line: check out the `v0.4.0` tag, run `mise install` and
`mise run install`, then `uv run tsdhn assets install` to fetch the matching
model bundle. The `tsdhn-ttt` wheel attached to this release installs on its own
with `uv pip install`.

Containers: pull `ghcr.io/totallynotdavid/tsdhn-api:v0.4.0`, `tsdhn-web:v0.4.0`
and `tsdhn-backup:v0.4.0`, then follow `docs/deploy.md`. The API's migrations
add a `model` column to the jobs table; jobs queued before it run the legacy
pipeline.

Report problems at <https://github.com/totallynotdavid/tsunami/issues>.
