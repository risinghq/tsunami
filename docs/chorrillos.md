# Chorrillos

What the research runs of [Inundation](inundation.md#research-runs) found at
Chorrillos, in the box 77.07-76.95 W and 12.25-12.13 S. They flood one rupture
of each magnitude with GeoClaw, compare our solver with it, and compare both
with Davila et al. (2025). The hazard's sea-surface heights stop at a 1′ cell
offshore ([Hazard](hazard.md)).

## Results

The ruptures lie on the Slab2 zone ([Hazard](hazard.md)). The offshore peak is
the linear model's at the 1′ cell. The other columns come from GeoClaw with
GLO-30 land. The south is the part of the box below 12.18 S.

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
of the Morro Solar. The water on land peaks at a median of 37 to 39 minutes.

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

## Bare ground and random slip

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

## Our solver against GeoClaw

`flood` and GeoClaw on the Mw 8.8 uniform rupture of the Slab2 zone, with GLO-30
land and n = 0.025.

| Solver  | Flooded (km²) | Deepest (m) | Reach (km) | Flooded in the south (km²) | Reach in the south (km) |
| ------- | ------------: | ----------: | ---------: | -------------------------: | ----------------------: |
| GeoClaw |          0.80 |         4.7 |       0.31 |                       0.53 |                    0.31 |
| ours    |          0.43 |         4.3 |       0.12 |                       0.25 |                    0.12 |

- **The deepest water is in the same place** in both runs: the foot of the Costa
  Verde at 77.03 W, 12.14 S.
- **The cells compare one to one.** `setup` centres GeoClaw's finest cells and
  its fgmax points on the GLO-30 pixels, where ours already sit. In the matched
  cells the median difference in the bed is 0.00 m.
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
limiter, and GeoClaw uses the MC limiter. The solver keeps minmod, because MC
overshoots the Monai valley run-up by 14% and the benchmark allows 10%
([Flood](flood.md#benchmarks)).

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
  run.
- The rupture is instantaneous.
- Up to 17 of the flooded cells lie on the edge of the box, so the flood
  continues a little past it.
