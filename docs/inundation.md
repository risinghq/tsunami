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

GLO-30 includes buildings and trees. `--terrain` replaces its land with DeltaDTM
(Pronk et al. 2024), which removes them, on the same cells. DeltaDTM stores all
ground above 30 m as 30 m, so GLO-30 keeps those cells.

Level 4 is forced over the box from minute 10. The water on land peaks at a
median of 37 to 39 minutes. The fgmax grid records the maximum depth there at
1″, about 30 m. Refining the whole domain overflows GeoClaw's limit of 10000
grids, because a near-field wave is tens of kilometres long.

Land that the earthquake lowers below the sea counts as flooded: `report`
subtracts the uplift from the bed GeoClaw records before it decides what was
land.

## Results

The offshore peak is the linear model's at the 1′ cell. The other columns come
from GeoClaw. The south is the part of the box below 12.18 S.

|  Mw | Slip (m) | Offshore peak (m) | Flooded (km²) | Deepest (m) | Reach (km) | Deepest in the south (m) |
| --: | -------: | ----------------: | ------------: | ----------: | ---------: | -----------------------: |
| 8.8 |      7.7 |               7.0 |          11.4 |        12.1 |        2.3 |                     10.3 |
| 8.9 |      9.3 |               7.5 |          12.9 |        13.7 |        2.4 |                     12.2 |
| 9.0 |     10.8 |               7.9 |          12.1 |        12.0 |        2.3 |                      9.7 |

About 95% of the flooded area is in the south, and the water reaches farthest
inland there. The deepest water of the whole box is at the foot of the Costa
Verde cliffs, in the north.

The flood does not grow with magnitude, because each rupture also lowers the
coast by a different amount. The water level off the southern shore is the 90th
percentile of the nearshore cells:

|  Mw | Coast lowered by (m) | Water above sea level (m) | Water above the lowered ground (m) |
| --: | -------------------: | ------------------------: | ---------------------------------: |
| 8.8 |                  1.1 |                       8.0 |                                9.1 |
| 8.9 |                  1.6 |                       9.2 |                               10.8 |
| 9.0 |                  0.5 |                       8.7 |                                9.1 |

### Bare ground and random slip

The same Mw 8.8 rupture, with DeltaDTM land. Random slip keeps the moment and
moves it into patches, so the largest slip grows while the average stays 7.7 m.

| Ground   | Slip                    | Largest slip (m) | Offshore peak (m) | Flooded (km²) | Deepest (m) | Reach (km) | Deepest in the south (m) |
| -------- | ----------------------- | ---------------: | ----------------: | ------------: | ----------: | ---------: | -----------------------: |
| GLO-30   | uniform                 |              7.7 |               7.0 |          11.4 |        12.1 |        2.3 |                     10.3 |
| DeltaDTM | uniform                 |              7.7 |               7.0 |          12.6 |        12.1 |        2.3 |                     10.2 |
| DeltaDTM | random, 50th percentile |             16.3 |               7.9 |          13.6 |        13.8 |        2.3 |                     11.0 |
| DeltaDTM | random, 98th percentile |             20.1 |              11.3 |          14.4 |        14.6 |        2.5 |                     10.4 |

- **Bare ground** floods 10% more area and changes no depth or reach by more
  than 0.15 m. On land up to 15 m high in the south it lies a mean of 0.2 m
  below GLO-30, and only 15% of that land drops by more than 1 m.
- **Random slip** floods up to 15% more than uniform slip on the same ground.
  The 98th percentile raises the offshore peak by 61%, but the reach by 9% and
  the depth in the south by 3%: the flat southern plain spreads the extra water
  sideways.
- **The deepest water stays at the Costa Verde** in every run, at 77.03 W, 12.13
  S, where the wave stands against the cliffs.

On poseidon, four threads, the three runs took 73, 66 and 56 minutes.

### Our solver against GeoClaw

`flood` on the Mw 8.8 uniform rupture with GLO-30 land, on GeoClaw's four
levels, for three Manning coefficients:

| Solver  | Manning n | Flooded (km²) | Deepest (m) | Reach (km) |
| ------- | --------: | ------------: | ----------: | ---------: |
| GeoClaw |     0.025 |          11.4 |        12.1 |        2.3 |
| ours    |     0.015 |           7.8 |        10.6 |        1.3 |
| ours    |     0.025 |           7.4 |        10.3 |        1.3 |
| ours    |     0.060 |           5.9 |         8.4 |        1.0 |

- **The deepest water is in the same place**, the foot of the Costa Verde at
  77.03 W, 12.14 S, in every run.
- **Friction acts as Androsov et al. (2024) found for Lima.** Raising n from
  0.015 to 0.06 shrinks their flooded area by 27%, from 30.0 to 21.9 km², and
  ours by 25%.
- **Ours floods about a third less and reaches about half as far.** Friction
  does not close the gap: n = 0.015, smoother than any city, adds 5% area and no
  reach.

Part of the gap opens before the wave reaches land. Both solvers lower the coast
by about the same amount, 1.17 m in ours and 1.1 m in GeoClaw's, so the source
and the uplift agree. Both schemes are of second order, but ours limits its
slopes with minmod, the most dissipative limiter, and GeoClaw uses the MC
limiter. Running our solver with MC slopes, at n = 0.025, tests that difference.
The level is the 95th percentile at the nearshore cells of the south:

| Solver       | Nearshore level (m) | Flooded (km²) | Deepest (m) | Reach (km) |
| ------------ | ------------------: | ------------: | ----------: | ---------: |
| GeoClaw      |                 8.0 |          11.4 |        12.1 |        2.3 |
| ours, minmod |                 6.7 |           7.4 |        10.3 |        1.3 |
| ours, MC     |                 7.7 |           8.1 |        11.3 |        1.3 |

- **The limiter explains most of the height lost on the shelf.** MC recovers 1.0
  of the 1.3 m missing near the shore, and half of the missing depth.
- **It does not explain the land.** MC adds 10% of area and almost no reach, so
  ours still floods 29% less than GeoClaw. The cause of the rest is not known.

The solver keeps minmod, because MC overshoots the Monai valley run-up by 14%
and the benchmark allows 10% ([Flood solver](flood.md#benchmarks)).

Mas et al. (2014) cannot be rerun: their paper does not publish its slip, so
this comparison with GeoClaw stands in for it.

## Against Davila et al. (2025)

Davila et al. flood Chorrillos with TUNAMI-N2 on grids nested down to 15 m. The
third scenario of their rupture 36 reaches 10.1 m deep and 2.5 km inland, and
the south of Chorrillos floods deepest.

- **Reach:** 2.3 to 2.4 km here, for all three magnitudes, and 2.5 km for the
  98th percentile of random slip.
- **Depth in the south:** 9.7 to 12.2 m. Mw 8.8 and 9.0 are within 0.4 m of
  theirs, and Mw 8.9 is 2.1 m deeper.
- **Where it is deepest:** the Costa Verde here, not the south. Neither bare
  ground nor random slip moves it. Their 15 m grid may not resolve the narrow
  beach below the cliffs, or their measure may leave it out; the paper does not
  say which.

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
- Between 40 and 47 flooded cells lie on the edge of the box, so the flood
  continues a little past it.

## References

Androsov, A., Harig, S., Zamora, N., Knauer, K. and Rakowsky, N. (2024).
Nonlinear processes in tsunami simulations for the Peruvian coast with focus on
Lima and Callao. Nat. Hazards Earth Syst. Sci., 24, 1635-1656.
doi:10.5194/nhess-24-1635-2024.

Pronk, M., Hooijer, A., Eilander, D., Haag, A., de Jong, T., Vousdoukas, M.,
Vernimmen, R., Ledoux, H. and Eleveld, M. (2024). DeltaDTM: a global coastal
digital terrain model. Sci. Data, 11, 273. doi:10.1038/s41597-024-03091-9.
