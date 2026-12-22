# Simulation pipeline

This guide follows one researcher run from its input to its reports. The engine
validates the model directory, prepares a run directory, and runs the model's
stages in order. The legacy model's stages are listed in `STAGES` in
`packages/tsdhn/tsdhn/legacy/model.py`, and each one hands its results to the
next in memory.

## Stage map

| Stage            | Takes                                            | Gives                                   | Files written                                                      |
| ---------------- | ------------------------------------------------ | --------------------------------------- | ------------------------------------------------------------------ |
| `fault_plane`    | The input, mechanism and bathymetry axes         | Fault plane, grid window, mechanism     | None                                                               |
| `uplift`         | Fault plane                                      | Initial sea-surface displacement        | None                                                               |
| `propagation`    | Displacement, bathymetry and gauge points        | Gauge records, maxima, arrivals, frames | `zfolder/green.dat`, `zfolder/zmax_a.grd`, `forecast/`, checkpoint |
| `max_height_map` | Maximum elevation, mechanism and stations        | Maximum-height display map              | `maxola.pdf`                                                       |
| `mareogram`      | Gauge records                                    | Corrected station reports               | `mareograma.svg`                                                   |
| `arrival_times`  | Epicentre and the model's `ttt_mundo/cortado.i2` | Arrival-time grid                       | None                                                               |
| `arrival_map`    | Arrival-time grid, bathymetry and mechanism      | Arrival-time map                        | `ttt.pdf`                                                          |

The worker reports these names as the job's `step`. The output files keep the
names DHN researchers know from the old pipeline.

The map stages also leave the grids and map specs they draw from
(`maxola.map.json`, `ttt.map.json`) beside their PDFs. Every stage reads the
model directory in place; nothing from the model is copied or linked into a run.

The `propagation` stage also writes the web map's grids in `forecast/`, named as
the forecast model names them ([below](#forecast-model)): the maximum height,
the arrival time and the frames, on the solver's own 4′ cells. The arrival is
the first sample at which the sea moves 1 cm, as in the forecast; it is not the
travel time that `ttt.pdf` draws. The frames are every 15th gauge sample, 15
minutes apart, on every 6th cell. A legacy job writes no `station_records` or
`tides`; `mareograma.svg` covers the stations.

## Forecast model

A job with `model: "forecast"` runs one stage, `forecast`, in `forecast/`
instead of the table above. It runs the `tsunami` package's forecast
([readme](../packages/tsunami/readme.md#forecast)) on the source that
`calculation.json` gives: the magnitude, epicentre and depth of the input, the
strike and dip of the mechanism, and a rake of 90°, since the large earthquakes
of the Peruvian margin are thrusts and the mechanism file gives no rake. The
stations are those of `tsdhn/data/stations.json`, which the travel times also
use. The bathymetry is `bathy/pacific-etopo-60s.nc` in the model directory, a
Pacific crop of ETOPO 2022 at 1' ([Deploy](deploy.md#forecast-bathymetry)).

| Output name                | File                     | Content                                 |
| -------------------------- | ------------------------ | --------------------------------------- |
| `max_height_grid`          | `forecast/zmax.u16`      | Highest sea, 16-bit, in metres          |
| `max_height_grid_header`   | `forecast/zmax.json`     | Bounds, shape and scale of that grid    |
| `arrival_time_grid`        | `forecast/arrival.u16`   | First passage of 1 cm, in seconds       |
| `arrival_time_grid_header` | `forecast/arrival.json`  | Bounds, shape and scale of that grid    |
| `surface_frames`           | `forecast/frames.i8`     | Sea surface every 5 min or more, 8-bit  |
| `surface_frames_header`    | `forecast/frames.json`   | Bounds, shape, times and scale of those |
| `station_records`          | `forecast/stations.json` | Each station's record, arrival, heights |
| `tides`                    | `forecast/tides.json`    | Each station's tide and mean high water |

A forecast job writes no PDF or SVG; the web app draws the grids itself. The two
`.u16` grids and the frames go to object storage; the headers, station records
and tides are a few kilobytes and stay in the job row ([Jobs](jobs.md#run)).

## Rounding between stages

The Fortran and MATLAB stages passed their results through fixed-width text
files. Each stage now rounds a value to the decimals its file held, so the next
stage computes on the same numbers it once read. `tsdhn/legacy/fixed_width.py`
does the rounding.

| Value                         | Old file       | Rounded to                                    |
| ----------------------------- | -------------- | --------------------------------------------- |
| Epicentre longitude, latitude | `hypo.dat`     | Two decimals                                  |
| Hypocentral depth             | `hypo.dat`     | Whole kilometres                              |
| Moment magnitude              | `hypo.dat`     | One decimal                                   |
| Mechanism for the maps        | `meca.dat`     | Two decimals, longitude in the `0..360` frame |
| Sea-surface displacement      | `deform_a.grd` | Three decimals, float32                       |
| Maximum elevation             | `zmax_a.grd`   | Three decimals, float32                       |
| Gauge elevation               | `green.dat`    | Three decimals                                |

The fault plane keeps the values `pfalla.inp` held: one-based grid indices,
slip, length and width in metres, strike, dip, a rake of 90° and the top-edge
depth in metres. Its grid window is the one-based inclusive bounds `xyo.dat`
held.

## Solver outputs

The tsunami stage writes its two results in the layouts DHN researchers read.
`tsdhn/legacy/fixed_width.py` owns both formats.

`zfolder/green.dat` has one row per sample, a row every 20 solver steps, or 60
seconds. Each row is the time in minutes from the origin as `F7.1`, then the
elevation in metres at each of the 17 virtual gauges as `F7.3`.
[Science](science.md#propagation) lists the step and sampling constants. The
Fortran declaration `(F7.1, 100F7.3)` only reserved room for 100 gauges.

`zfolder/zmax_a.grd` has one row of the solver grid per line, 2461 rows, with
one `F8.3` field per cell and no separator beyond the field width. Each value is
the greatest positive elevation over the 60-second samples, not over every
solver step.

| File                 | Value type             | Transformation                                 |
| -------------------- | ---------------------- | ---------------------------------------------- |
| `zfolder/green.dat`  | Sampled solver values  | Every 60 seconds, three decimal places         |
| `zfolder/zmax_a.grd` | Sampled solver maximum | Every 60 seconds, three decimal places         |
| `mareograma.svg`     | Report plot            | Corrected station values and display scale     |
| `maxola.pdf`         | Display map            | Grid values rescaled to a 12 m display maximum |

Use the two `zfolder` files for solver values. The PDF and SVG files are report
products.

## Resume behavior

The two long stages save their state in the run directory.

A coast flood writes `inundation.checkpoint.npz` every five minutes: the state
of each grid, the maxima so far and a fingerprint of the ground, the sea, the
friction and the precision it started from. A resumed run continues from it and
ends with the same numbers as a run that never stopped. A file that cannot be
read, has another version or has another fingerprint is logged and the flood
starts over. Bump `_VERSION` in `packages/tsunami/tsunami/flood/checkpoint.py`
when the meaning of the saved state changes.

The tsunami stage writes `tsunami.checkpoint.npz` every 2,000 solver steps. It
holds a solver version, the last completed step `k`, the elevation buffers `z1`
and `z2`, the momentum buffers `m1` and `m2`, the discharge buffers `n1` and
`n2`, the sampled maximum `zmax`, and the gauge rows sampled so far. It is
written after a buffer swap, so a resumed run starts at a complete step.

A resumed run reruns the short stages and continues the solver from the
checkpoint. The solver accepts a checkpoint only when all of these hold:

1. Its version equals `_SOLVER_VERSION` in
   `packages/tsdhn/tsdhn/legacy/propagation.py`.
2. Each grid has shape `(IA, JA)` and dtype `float32`.
3. `k` is between zero and `KE`, inclusive.
4. It holds exactly the gauge rows that steps 1 to `k` sample, one column per
   gauge.

Otherwise it logs the checkpoint as unusable and starts at step zero. A finished
run deletes the checkpoint. Bump `_SOLVER_VERSION` when the meaning or order of
the saved state changes.

The engine runs the tsunami stage in a workspace that can be reused after a
worker restart. The worker's workspace lock and run rules are in
[Jobs](jobs.md#workspace).

## Find the implementation

[Architecture](architecture.md#where-the-code-is) lists the code for each stage.
