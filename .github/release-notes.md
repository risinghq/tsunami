tsdhn 0.0.1 is out.

The project now lives at risinghq/tsunami and its version count starts again.
Earlier tags, releases and container images are deleted; this release replaces
them. The public site moves to https://tsunami.rising.sh.

The repository holds two simulation models behind one web app and API. `legacy`
is the DHN pipeline: uplift, propagation, the maximum height map, mareograms and
arrival times, computed natively without GMT or Fortran. `forecast` is the
`tsunami` package: earthquake sources and their seafloor uplift, propagation
over the ETOPO Pacific grid, Green's functions per gauge, and the astronomical
tide at arrival from TICON constants. docs/events.md checks it against Pisco,
Maule, Iquique and Illapel. Every API job names its model in `"model"`; the web
app and `tsdhn run --model` default to `forecast`.

## Install

Command line: check out the `v0.0.1` tag, run `mise install` and
`mise run install`, then `uv run tsdhn assets install` to fetch the model bundle
attached to this release. The `tsdhn-ttt` wheel attached here installs on its
own with `uv pip install`.

Containers: pull `ghcr.io/risinghq/tsdhn-api:v0.0.1`, `tsdhn-web:v0.0.1` and
`tsdhn-backup:v0.0.1`, then follow `docs/deploy.md`.

## Known problems

None known.

Report problems at <https://github.com/risinghq/tsunami/issues>.
