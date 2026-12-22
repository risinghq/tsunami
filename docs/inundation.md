# Inundation

A forecast stops at a 1′ cell offshore. `tsdhn run --coast` carries the same
source onto the land of one coast, on nested grids down to 1″ cells, and
measures the water there with our own solver ([Flood](flood.md)).

```sh
mise run model:bathy
mise run model:coasts
uv run tsdhn run --mw 8.8 --lat -12.5 --lon -77.4 --coast callao --terrain deltadtm
```

`--terrain` picks the elevation model of the land. Without it, the run takes the
coast's first model in the table below. A coast or model that is not in the
table is refused before the forecast starts:

```text
Invalid value: Value error, no coast nowhere; there is chimbote, callao,
chorrillos, pisco
```

`--datum` picks the still sea the wave rides on: `msl`, mean sea level and the
default, or `mhw`, mean high water ([Sea level](#sea-level)).

On the site, the new-run form offers the same coasts, models and sea levels, and
starts at mean high water. A run that floods a coast gets a flood job, which
only a worker started with `flood` in `TSDHN_WORKER_KINDS` takes
([Jobs](jobs.md#claim)).

## Coasts

| Coast        | Elevation models             |
| ------------ | ---------------------------- |
| `chimbote`   | `deltadtm`, `glo30`          |
| `callao`     | `deltadtm`, `gem15`, `glo30` |
| `chorrillos` | `deltadtm`, `gem15`, `glo30` |
| `pisco`      | `deltadtm`, `gem15`, `glo30` |

`packages/tsdhn/tsdhn/data/coasts.json` holds each coast's box, models and tide
gauge. The model directory needs the coast's prepared file at `coasts/ID.h5`
([Prepared coasts](#prepared-coasts)). The outer grid must reach from the source
to the coast at the bathymetry's own 1′ step, so a source too far away is
refused before the run starts.

## Output

The run writes under `inundation/` in its run directory
([`tsdhn/flood.py`](../packages/tsdhn/tsdhn/flood.py)):

| File            | Holds                                                                      |
| --------------- | -------------------------------------------------------------------------- |
| `flood.u16`     | The deepest water on land in each 1″ cell, in metres                       |
| `flood.json`    | The grid's bounds, size and scale, as `tsunami.gridfile` says              |
| `flood.tif`     | The same depths as a float32 GeoTIFF on EPSG:4326, for a GIS               |
| `flooding.json` | The coast, the model, the sea level, the run length and the measures below |

`flooding.json` gives the flooded area in km² (`area`), the deepest water on
land in metres and where it stands (`deepest`, `deepest_at`), and how far inland
the water reached in km and where (`reach`, `reach_at`). A coast that stays dry
has no place, so its `deepest_at` and `reach_at` are `null`.

Its `datum` names the sea level the run used, and `sea_level` gives that level
in metres above mean sea level. A summary without them ran at mean sea level.

## Grids

The run nests four fixed grids
([`inundation/nested.py`](../packages/tsunami/tsunami/inundation/nested.py)).
Each one is fed at its sides by the grid around it:

| Level | Cell | Covers                                  |
| ----: | ---: | --------------------------------------- |
|     1 |   1′ | the source and the coast, with open sea |
|     2 |  15″ | 1.25° around the box                    |
|     3 |   3″ | 0.3° around the box                     |
|     4 |   1″ | the box and a margin of a tenth of it   |

ETOPO 2022 gives the sea floor, at 60″ for level 1 and 15″ for levels 2 and 3.
On level 4, land comes from the elevation model the run names, and sea from
ETOPO 15″. Friction is one Manning coefficient, 0.025, on land and sea.

Land that the earthquake lowers below the sea counts as flooded: the measures
subtract the uplift from the bed before they decide what was land.

## Sea level

The wave rides on a still sea for the whole run. Mean high water is the planning
basis, as in NOAA's forecast models
([Tang et al. 2009](https://doi.org/10.1029/2009JC005476)). Its height is the
`mhw` of the coast's gauge
([Tide at the stations](science.md#tide-at-the-stations)):

| Coast                  | Gauge   | Mean high water (m) |
| ---------------------- | ------- | ------------------: |
| `chimbote`             | `chimb` |                0.33 |
| `callao`, `chorrillos` | `call`  |                0.27 |
| `pisco`                | `pisco` |                0.29 |

The solver's still water is at zero, so the run lowers the ground of every grid
by that height instead (`Ground.under`). Land is what stands above the chosen
sea: ground that high water already covers does not count as flooded, and depth
and reach are measured from the raised sea and its shore.

A fixed level leaves out the tide's rise and fall during the run and its
currents. On an open coast the tide and the wave add up almost linearly
([Zhang et al. 2011](https://doi.org/10.1016/j.ocemod.2011.09.005)).

## Elevation models

A flood needs the height of the ground at the shore to within a metre or two.
The wave offshore depends on the sea floor, which ETOPO gives well enough: our
solver matches GeoClaw's offshore gauges at Callao to within a few centimetres
([Worked events](events.md#misfits)). Run-up on a narrow beach depends on the
land model.

| Model      | Kind               |    Cells | Licence           | Use here                                 |
| ---------- | ------------------ | -------: | ----------------- | ---------------------------------------- |
| GLO-30     | surface            |       1″ | free, with credit | `glo30`, `--dem`                         |
| DeltaDTM   | bare earth         |       1″ | CC BY 4.0         | `deltadtm`                               |
| FABDEM     | bare earth         |       1″ | CC BY-NC-SA 4.0   | `--terrain`, research only               |
| GEM-15     | both               |     15 m | CC BY 4.0         | `gem15`, regridded to 1″                 |
| ETOPO 2022 | sea floor and land | 15″, 60″ | public domain     | `--etopo15`, `--etopo60`, `--bathymetry` |

- **GLO-30** (Copernicus) is a radar surface model. It measures the top of roofs
  and trees, so a city or a palm grove stands higher than its streets. It sets
  the sea to 0 m.
- **DeltaDTM** (Pronk et al. 2024) takes GLO-30, removes buildings and trees
  with ICESat-2 and GEDI lidar, and keeps only coastal lowland. It stores all
  ground above 30 m as 30 m, and `merge` keeps GLO-30 in those cells.
- **FABDEM** (Hawker et al. 2022) removes buildings and trees from GLO-30 with a
  model trained on lidar. Its licence forbids commercial use without a licence
  from Fathom, so it serves comparisons, and no prepared coast carries it. Its
  tiles use integer prediction and -9999 for no data, which `read_geotiff`
  rejects; `gdalwarp -srcnodata -9999 -dstnodata nan -co PREDICTOR=3` rewrites
  them.
- **GEM-15** (Batchu et al. 2026) is Google's experimental model from sub-metre
  optical stereo imagery, with a surface and a bare-earth layer at 15 m. Against
  airborne lidar its bare-earth layer has a root-mean-square error of 1.6 m,
  against 3.6 m for FABDEM. It has gaps, such as part of Lurín, and stripes
  along satellite orbits in some deserts (Elkhrachy 2026). `gdalwarp -r average`
  puts it on GLO-30's cells, with the gaps left empty so GLO-30 fills them.

No public lidar covers Lima, Callao, Pisco or Chimbote. Studies of Callao built
their shore from the Peruvian Navy's (DHN) nautical charts and survey data that
is not public (Adriano et al. 2013; Androsov et al. 2024). DHN publishes raster
charts of Callao, Conchán and Ancón for non-commercial use, as images; their
soundings would have to be digitised.

## Prepared coasts

`coast` writes one HDF5 file with all the elevation a flood of one box needs
near the shore: ETOPO at 15″ around it, and the box's ground on the GLO-30
cells, once per elevation model. `Coast.read` opens it, and its `on` gives
`inundate` the ground of one model. A machine that floods a prepared coast needs
no tile, only the 1′ bathymetry.

```sh
python -m tsunami.inundation coast --box -77.07 -76.95 -12.25 -12.13 \
  --etopo15 ETOPO_2022_v1_15s_N00W090_surface.nc \
  --dem Copernicus_DSM_COG_10_S13_00_W077_00_DEM.tif \
        Copernicus_DSM_COG_10_S13_00_W078_00_DEM.tif \
  --terrain deltadtm DeltaDTM_v1_1_S13W077.tif DeltaDTM_v1_1_S13W078.tif \
  --terrain gem15 GEM15_S13W077.tif GEM15_S13W078.tif \
  --out chorrillos.h5
```

`--terrain NAME TILE...` repeats, once per bare-earth model. `--etopo15` takes
every tile that 1.25° around the box touches. The command prints `changed`, the
share of the land under 30 m whose height each model changes. A low share means
gaps in the model or the wrong tiles.

[Deploy](deploy.md#flood-coasts) says where the four published files live and
how a new coast is added.

## Research runs

`python -m tsunami.inundation` floods one rupture from a zone's Green's
functions with GeoClaw or with our solver, from the raw tiles instead of a
prepared coast. [Chorrillos](chorrillos.md) holds what these runs found.

```sh
python -m tsunami.inundation setup --etopo60 ETOPO_2022_v1_60s_N90W180_bed.nc \
  --etopo15 ETOPO_2022_v1_15s_N00W090_surface.nc \
  --dem Copernicus_DSM_COG_10_S13_00_W077_00_DEM.tif \
        Copernicus_DSM_COG_10_S13_00_W078_00_DEM.tif \
  --terrain DeltaDTM_v1_1_S13W077.tif DeltaDTM_v1_1_S13W078.tif \
  --greens zone-60s.greens --mw 8.8 --out runs/mw88
cd runs/mw88 && python setrun.py && xgeoclaw && cd -
python -m tsunami.inundation report runs/mw88
python -m tsunami.inundation report runs/mw88 --box -77.07 -76.95 -12.25 -12.18
```

`setup` picks the uniform-slip scenario of the magnitude that the zone's Green's
functions give the highest peak at Chorrillos. It writes GeoClaw's input files
for that scenario into the run directory. `--percentile P` gives the same
rupture random slip with the same moment: of 1000 draws, the one whose peak at
the port is nearest that percentile. `setrun.py` runs under clawpack's Python
and imports nothing from tsunami. `report` reads GeoClaw's fgmax output and
prints the flooded area, the deepest water on land and how far inland the water
reached, as JSON. `--box W E S N` measures only that part of the run.

The research runs cover the hazard domain, 83-72.5 W and 17.5-7 S, at level 1.
GeoClaw refines the same regions as the table in [Grids](#grids), and forces
level 4 over the box from minute 10. Its fgmax grid records the maximum depth
there at 1″, about 30 m. Refining the whole domain overflows GeoClaw's limit of
10000 grids, because a near-field wave is tens of kilometres long. A GeoClaw run
of 2.5 hours takes about 2 hours on a four-core desk.

`flood` runs the same scenario with our solver and prints the same JSON as
`report`. It takes the `setup` inputs except `--out`, plus `--manning N`. With
`--out DIR` it also saves its maxima there, and `report DIR` then measures them
like a GeoClaw run.

```sh
python -m tsunami.inundation flood --etopo60 ETOPO_2022_v1_60s_N90W180_bed.nc \
  --etopo15 ETOPO_2022_v1_15s_N00W090_surface.nc \
  --dem Copernicus_DSM_COG_10_S13_00_W077_00_DEM.tif \
        Copernicus_DSM_COG_10_S13_00_W078_00_DEM.tif \
  --greens zone-60s.greens --mw 8.8 --out runs/mw88-ours
python -m tsunami.inundation report runs/mw88-ours --box -77.07 -76.95 -12.25 -12.18
```

[performance.md](performance.md#flood-in-float32) gives the time a full run
takes.

## References

Adriano, B., Mas, E., Koshimura, S., Fujii, Y., Yauri, S., Jimenez, C. and
Yanagisawa, H. (2013). Tsunami inundation mapping in Lima, for two tsunami
source scenarios. J. Disaster Res., 8(2), 274-284. doi:10.20965/jdr.2013.p0274.

Androsov, A., Harig, S., Zamora, N., Knauer, K. and Rakowsky, N. (2024).
Nonlinear processes in tsunami simulations for the Peruvian coast with focus on
Lima and Callao. Nat. Hazards Earth Syst. Sci., 24, 1635-1656.
doi:10.5194/nhess-24-1635-2024.

Batchu, V., Neumann, M., Li, T., Allen, B., Zhang, J. and Van Arsdale, C.
(2026). GEM-15: global surface and terrain elevation models (15 meters) from
sub-meter optical stereo imagery. EarthArXiv preprint. doi:10.31223/X55N75.

Elkhrachy, I. (2026). Inherited reference artefacts in Google's GEM-15.
EarthArXiv preprint. doi:10.31223/X5DV5N.

Hawker, L., Uhe, P., Paulo, L., Sosa, J., Savage, J., Sampson, C. and Neal, J.
(2022). A 30 m global map of elevation with forests and buildings removed.
Environ. Res. Lett., 17, 024016. doi:10.1088/1748-9326/ac4d4f.

Pronk, M., Hooijer, A., Eilander, D., Haag, A., de Jong, T., Vousdoukas, M.,
Vernimmen, R., Ledoux, H. and Eleveld, M. (2024). DeltaDTM: a global coastal
digital terrain model. Sci. Data, 11, 273. doi:10.1038/s41597-024-03091-9.
