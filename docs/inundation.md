# Inundation

`python -m tsunami.inundation` floods Chorrillos with GeoClaw, or with our own
solver, for one rupture of each magnitude and compares the result with Davila et
al. (2025). The hazard's sea-surface heights stop at a 1′ cell offshore
([Hazard](hazard.md)). This page carries the wave onto land.

## Run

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

A run of 2.5 hours takes about 2 hours on a four-core desk.

`flood` runs the same scenario with our own solver ([Flood](flood.md)) instead
of GeoClaw, and prints the same JSON as `report`. It takes the `setup` inputs
except `--out`, plus `--manning N`. With `--out DIR` it also saves its maxima
there, and `report DIR` then measures them like a GeoClaw run.

```sh
python -m tsunami.inundation flood --etopo60 ETOPO_2022_v1_60s_N90W180_bed.nc \
  --etopo15 ETOPO_2022_v1_15s_N00W090_surface.nc \
  --dem Copernicus_DSM_COG_10_S13_00_W077_00_DEM.tif \
        Copernicus_DSM_COG_10_S13_00_W078_00_DEM.tif \
  --greens zone-60s.greens --mw 8.8 --out runs/mw88-ours
python -m tsunami.inundation report runs/mw88-ours --box -77.07 -76.95 -12.25 -12.18
```

A `flood` run of 2.5 hours takes about 36 minutes on twenty threads.

### Prepared coasts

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

## Grids

The run covers the hazard domain, 83-72.5 W and 17.5-7 S, at four levels:

| Level | Cell | Where it may refine                      |
| ----: | ---: | ---------------------------------------- |
|     1 |   1′ | the whole domain                         |
|     2 |  15″ | 1.25° around the Chorrillos box          |
|     3 |   3″ | 0.3° around the Chorrillos box           |
|     4 |   1″ | the box, 77.07-76.95 W and 12.25-12.13 S |

ETOPO 2022 gives the topography, at 60″ for the domain and 15″ for levels 2
and 3. Over the box and a margin of a tenth of its width, land comes from
Copernicus GLO-30 and sea from ETOPO 15″. GLO-30 sets the sea to 0 m, and ETOPO
smears the shore over its 15″ cells.

GLO-30 includes buildings and trees. `--terrain` replaces its land with a
bare-earth model on the same cells ([Elevation models](#elevation-models)).

Level 4 is forced over the box from minute 10. The water on land peaks at a
median of 37 to 39 minutes. The fgmax grid records the maximum depth there at
1″, about 30 m. Refining the whole domain overflows GeoClaw's limit of 10000
grids, because a near-field wave is tens of kilometres long.

Land that the earthquake lowers below the sea counts as flooded: `report`
subtracts the uplift from the bed GeoClaw records before it decides what was
land.

## Elevation models

A flood needs the height of the ground at the shore to within a metre or two.
The wave offshore depends on the sea floor, which ETOPO gives well enough: our
solver matches GeoClaw's offshore gauges at Callao to within a few centimetres
([Worked events](events.md#misfits)). Run-up on a narrow beach depends on the
land model.

| Model      | Kind               |    Cells | Licence           | Use here                                 |
| ---------- | ------------------ | -------: | ----------------- | ---------------------------------------- |
| GLO-30     | surface            |       1″ | free, with credit | `--dem`, the default land                |
| DeltaDTM   | bare earth         |       1″ | CC BY 4.0         | `--terrain`                              |
| FABDEM     | bare earth         |       1″ | CC BY-NC-SA 4.0   | `--terrain`, research only               |
| GEM-15     | both               |     15 m | CC BY 4.0         | `--terrain`, regridded to 1″             |
| ETOPO 2022 | sea floor and land | 15″, 60″ | public domain     | `--etopo15`, `--etopo60`, `--bathymetry` |

- **GLO-30** (Copernicus) is a radar surface model. It measures the top of roofs
  and trees, so a city or a palm grove stands higher than its streets. It sets
  the sea to 0 m.
- **DeltaDTM** (Pronk et al. 2024) takes GLO-30, removes buildings and trees
  with ICESat-2 and GEDI lidar, and keeps only coastal lowland. It stores all
  ground above 30 m as 30 m, and `merge` keeps GLO-30 in those cells.
- **FABDEM** (Hawker et al. 2022) removes buildings and trees from GLO-30 with a
  model trained on lidar. Its licence forbids commercial use without a licence
  from Fathom, so it serves comparisons, not the product. Its tiles use integer
  prediction and -9999 for no data, which `read_geotiff` rejects;
  `gdalwarp -srcnodata -9999 -dstnodata nan -co PREDICTOR=3` rewrites them.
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

## Results

The ruptures lie on the Slab2 zone ([Hazard](hazard.md)). The offshore peak is
the linear model's at the 1′ cell. The other columns come from GeoClaw. The
south is the part of the box below 12.18 S.

|  Mw | Slip (m) | Offshore peak (m) | Flooded (km²) | Flooded in the south (km²) | Deepest (m) | Reach (km) | Deepest in the south (m) |
| --: | -------: | ----------------: | ------------: | -------------------------: | ----------: | ---------: | -----------------------: |
| 8.8 |      7.7 |               6.1 |          0.80 |                       0.53 |         4.7 |        0.3 |                      3.6 |
| 8.9 |      9.3 |               6.7 |           6.6 |                        6.2 |         8.0 |        2.0 |                      6.4 |
| 9.0 |     10.8 |               7.3 |           9.0 |                        8.5 |        10.0 |        2.2 |                      8.1 |

The flood grows eightfold from Mw 8.8 to 8.9, and the reach sixfold. At Mw 8.8
the water stops at the edge of the flat southern plain, 3.2 to 3.6 m high at
12.21 to 12.23 S. At Mw 8.9 it crosses the plain, and 94% of the flood is in the
south. The deepest water of Mw 8.8 is at the foot of the Costa Verde cliffs, at
77.03 W, 12.14 S. Mw 8.9 and 9.0 put it at 77.03 W, 12.17 S, on the shore north
of the Morro Solar.

Each rupture also raises the southern coast. The nearshore cells are those 0 to
20 m deep before the event, in the south. The table gives their median uplift
and the 90th percentile of their highest water:

|  Mw | Coast raised by (m) | Water above sea level (m) | Water above the raised ground (m) |
| --: | ------------------: | ------------------------: | --------------------------------: |
| 8.8 |                0.63 |                       3.9 |                               3.3 |
| 8.9 |                0.26 |                       6.3 |                               6.0 |
| 9.0 |                0.28 |                       7.6 |                               7.3 |

Mw 8.8 lifts the coast more than twice as much as the larger ruptures, which
reach deeper under the shore, and its water stands 3.3 m above the raised
ground: just below the plain.

### Bare ground and random slip

The same Mw 8.8 rupture, with DeltaDTM land. Random slip keeps the moment and
moves it into patches, so the largest slip grows while the average stays 7.7 m.

| Ground   | Slip                    | Largest slip (m) | Offshore peak (m) | Coast raised by (m) | Flooded (km²) | Deepest (m) | Reach (km) | Deepest in the south (m) |
| -------- | ----------------------- | ---------------: | ----------------: | ------------------: | ------------: | ----------: | ---------: | -----------------------: |
| GLO-30   | uniform                 |              7.7 |               6.1 |                0.63 |          0.80 |         4.7 |        0.3 |                      3.6 |
| DeltaDTM | uniform                 |              7.7 |               6.1 |                0.63 |          0.86 |         4.7 |        0.4 |                      3.6 |
| DeltaDTM | random, 50th percentile |             15.0 |               6.2 |                0.10 |           4.4 |         5.7 |        2.0 |                      4.6 |
| DeltaDTM | random, 98th percentile |             18.1 |              10.8 |                0.10 |          12.5 |        11.6 |        2.3 |                      8.1 |

- **Bare ground** floods 0.86 km² against 0.80, with the same depth. The reach
  grows from 0.31 to 0.37 km.
- **Random slip at the 50th percentile** floods five times the area of uniform
  slip on the same ground, with nearly the same offshore peak. It raises the
  coast by 0.10 m instead of 0.63 m, so its water stands 4.4 m above the raised
  ground and crosses the plain.
- **The 98th percentile** floods 12.5 km², more than Mw 9.0 with uniform slip,
  and reaches 2.3 km.
- **The deepest water stays at the Costa Verde** in every Mw 8.8 run, at 77.03
  W, 12.13 to 12.14 S, where the wave stands against the cliffs.

The flood at Chorrillos depends on the uplift under the coast as much as on the
offshore peak: a few tenths of a metre decide whether the water crosses the
plain.

On zeus, four threads each, two runs at a time took 88 to 92 minutes; the 98th
percentile alone took 56 minutes.

### Our solver against GeoClaw

`flood` and GeoClaw on the Mw 8.8 uniform rupture of the Slab2 zone, with GLO-30
land and n = 0.025. GeoClaw ran on zeus with six threads in 47 minutes.

| Solver  | Flooded (km²) | Deepest (m) | Reach (km) | Flooded in the south (km²) | Reach in the south (km) |
| ------- | ------------: | ----------: | ---------: | -------------------------: | ----------------------: |
| GeoClaw |          0.80 |         4.7 |       0.31 |                       0.53 |                    0.31 |
| ours    |          0.43 |         4.3 |       0.12 |                       0.25 |                    0.12 |

- **The deepest water is in the same place** in both runs: the foot of the Costa
  Verde at 77.03 W, 12.14 S.
- **The cells compare one to one.** `setup` centres GeoClaw's finest cells and
  its fgmax points on the GLO-30 pixels, where ours already sit. Off the pixels,
  each GeoClaw cell averaged four of them. In the matched cells the median
  difference in the bed is 0.00 m.
- **Ours floods half as much land in the south.** Almost all of the land only
  GeoClaw floods is a flat plain 3.2 to 3.6 m high, at 12.21 to 12.23 S. The bed
  there is the same in both runs, to a median of 0.1 m. GeoClaw covers it with a
  median 0.36 m of water.
- **The cause is the height of the water at the shore.** Ours' highest water is
  0.13 to 0.16 m lower than GeoClaw's in the first 20 m of depth, and 0.07 m
  lower from 20 to 200 m. On the plain that is half the depth GeoClaw puts
  there. On the land both flood, GeoClaw's water is a median 0.20 m higher.

This rupture raises the southern coast by 0.6 m, and the matched beds show both
solvers raise it alike, so the height is lost on the shelf. Both schemes are of
second order, but ours limits its slopes with minmod, the most dissipative
limiter, and GeoClaw uses the MC limiter. On the zone before Slab2, MC slopes
recovered 1.0 of the 1.3 m ours lost near the shore. The solver keeps minmod,
because MC overshoots the Monai valley run-up by 14% and the benchmark allows
10% ([Flood solver](flood.md#benchmarks)).

Mas et al. (2014) cannot be rerun: their paper does not publish its slip, so
this comparison with GeoClaw stands in for it.

## Against Davila et al. (2025)

Davila et al. flood Chorrillos with TUNAMI-N2 on grids nested down to 15 m. The
third scenario of their rupture 36 reaches 10.1 m deep and 2.5 km inland, and
the south of Chorrillos floods deepest.

- **Reach:** 2.0 and 2.2 km here for Mw 8.9 and 9.0, and 2.3 km for the 98th
  percentile of random slip. Uniform slip at Mw 8.8 reaches 0.3 km.
- **Depth in the south:** at most 8.1 m here, for Mw 9.0 and the 98th
  percentile, 2.0 m below theirs.
- **Where it is deepest:** the Costa Verde or the shore north of the Morro Solar
  here, not the south. Neither bare ground nor random slip moves it south. Their
  15 m grid may not resolve the narrow beach below the cliffs, or their measure
  may leave it out; the paper does not say which.

The slip and the ground model differ between the two studies, so the agreement
does not validate either one.

## Limits

- Each magnitude is run for the uniform-slip scenario highest at Chorrillos.
  Random slip is run for Mw 8.8 only, at two percentiles.
- No ground survey checks either terrain model in the box. DeltaDTM lowers the
  city by little, so either GLO-30 was already near street level or DeltaDTM
  leaves many buildings in.
- Friction is one Manning coefficient on land and sea: 0.025 in every GeoClaw
  run, and three values in ours.
- The rupture is instantaneous.
- Up to 17 of the flooded cells lie on the edge of the box, so the flood
  continues a little past it.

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
