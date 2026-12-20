# tsdhn

`tsdhn` is the simulation engine and researcher CLI. The CLI, API, and worker
run the same Python pipeline. The [root README](../../readme.md#install) covers
installation and a first run.

## Commands

| Command                | Purpose                                          |
| ---------------------- | ------------------------------------------------ |
| `tsdhn assets install` | Download and install the versioned model data    |
| `tsdhn assets status`  | Print the install state of a model version       |
| `tsdhn doctor`         | Report whether the model data resolves           |
| `tsdhn calc`           | Preview source parameters and port arrival times |
| `tsdhn run`            | Run the complete pipeline                        |
| `tsdhn tides fit`      | Fit the tide constants of every station's gauge  |

`calc` and `run` take `--mw` (default 9.0), `--lat` (-20.5), `--lon` (-70.5),
`--depth` in km (12.0) and `--origin`, the origin time in ISO 8601 (UTC unless
it names an offset; now when omitted). Use `--model-version` to select an
installed dataset and `--model-dir` to use a specific directory. `run` also
takes `--work-dir` to choose the run directory and `--model`: `forecast` (the
default) writes the grids and gauge series, and `legacy` runs the DHN pipeline
and its PDF reports. Run `uv run tsdhn run --help` for every option.

### Flood a coast

`run --coast ID` continues a forecast onto the land of one coast, on nested
grids down to 1″ ([Inundation](../../docs/inundation.md)). `--terrain NAME`
picks the elevation model of the ground; without it, the run takes the coast's
first.

| Coast        | Elevation models             |
| ------------ | ---------------------------- |
| `chimbote`   | `deltadtm`, `glo30`          |
| `callao`     | `deltadtm`, `gem15`, `glo30` |
| `chorrillos` | `deltadtm`, `gem15`, `glo30` |
| `pisco`      | `deltadtm`, `gem15`, `glo30` |

`tsdhn/data/coasts.json` holds this list. The model directory needs the coast's
prepared file at `coasts/ID.h5`. The outer grid must reach from the source to
the coast at the bathymetry's own 1′ step, so a source too far away is refused
before the run starts.

## Model files

Model files resolve in this order:

1. `--model-dir`.
2. `TSDHN_MODEL_DIR`.
3. The installed model version.

`tsdhn assets install` stores a versioned archive under
`$XDG_DATA_HOME/tsdhn/models`, or `$HOME/.local/share/tsdhn/models` when
`XDG_DATA_HOME` is unset. `TSDHN_DATA_HOME` takes precedence over both and
selects the data root itself.

The report stages draw maps with the `tidemap` binary, and travel times come
from `tsdhn-ttt`. Each map leaves its spec (`*.map.json`) and grids beside the
PDF, so `tidemap render` can redraw it as SVG or PNG.
[Parity](../../docs/parity.md) covers the Fortran programs used for comparison.

## Tides

`tsdhn/data/tides.json` holds the tide constants of each station's IOC gauge.
`tsdhn tides fit --start YYYY-MM-DD` downloads `--days` of record (365 by
default) into `--cache`, fits each gauge and rewrites the file. Run it again
when a gauge is added to `tsdhn/data/stations.json` or a year of new record is
available. [Science](../../docs/science.md#tide-at-the-stations) describes the
fit.

## Outputs

| File                 | Meaning                                        |
| -------------------- | ---------------------------------------------- |
| `input.json`         | The parameters of the run                      |
| `runtime.json`       | Model version, model directory and tool status |
| `calculation.json`   | Source parameters and fault rectangle          |
| `travel_times.json`  | Port arrival times and distances               |
| `travel_times.csv`   | The same arrival times as CSV                  |
| `zfolder/green.dat`  | Sampled solver elevations at virtual gauges    |
| `zfolder/zmax_a.grd` | Sampled maximum positive solver elevation      |
| `maxola.pdf`         | Display map made from the maximum grid         |
| `ttt.pdf`            | Arrival-time map from the `tsdhn-ttt` grid     |
| `mareograma.svg`     | Selected station series after report scaling   |

The run collects `maxola.pdf`, `ttt.pdf` and `mareograma.svg` only when the
report stages produced them. A run of the forecast model writes grids, station
records and the tide at the stations under `forecast/` instead
([Pipeline](../../docs/pipeline.md#forecast-model)). A forecast that floods a
coast adds:

| File                       | Meaning                                                        |
| -------------------------- | -------------------------------------------------------------- |
| `inundation/flood.u16`     | Deepest water over each cell of land that was dry before       |
| `inundation/flood.json`    | That grid's axes, scale and unit                               |
| `inundation/flooding.json` | Flooded area, deepest water and reach inland, and their places |

[Pipeline](../../docs/pipeline.md) describes the raw solver files and the report
transformations. [Science](../../docs/science.md) states the numerical rules.
[Architecture](../../docs/architecture.md#where-the-code-is) lists where each
part of the engine lives.
