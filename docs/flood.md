# Flood

`tsunami.flood` solves the nonlinear shallow-water equations with wetting and
drying. It carries a wave from the shelf onto land and measures how far and how
high it climbs. The leapfrog in `tsunami.propagation` stays the ocean model: it
is linear and assumes the sea is much deeper than the wave. Near the shore
neither holds, so a run hands the coastal sea to this solver.
[Inundation](inundation.md) runs it for one coast on nested grids, and
[Chorrillos](chorrillos.md) compares it with GeoClaw.

## Use

```python
import numpy as np
from tsunami.flood import Flood, Grid

grid = Grid(bed, dx=1 / 3600, dy=1 / 3600, x0=-77.1, y0=-12.3, spherical=True)
flood = Flood(grid, np.maximum(surface, bed), manning=0.025, sides="open")
flood.run(3600.0)
depth_on_land = np.where(bed > 0, flood.max_depth, 0.0)
```

- `bed` holds metres, positive up, one row per latitude from south to north.
- `surface` is the starting water level. Where it lies below the bed, the cell
  starts dry.
- `manning` is a number or one value per cell, in s/m^(1/3).
- `sides` is `"wall"` or `"open"`, a level, a `Nest`, or four of them in the
  order west, east, south, north. An open side radiates: the ghost cell takes
  the outgoing Riemann invariant u ± 2√(gh) from inside and the incoming one
  from a still sea at the level the edge cell started at, so a wave crosses the
  side and nothing comes back. Copying the edge cell into the ghosts, the
  zero-gradient rule, has nothing that pulls the sea back to its level; on the
  Okushiri 8" grid an outflow over a 500 m step in the bed at the north edge fed
  itself until the sea there stood 2000 m low.
- On a spherical grid `dx` and `dy` are degrees.
- `dtype` is the precision of the fields, float64 by default. `inundate` runs in
  [float32](performance.md#flood-in-float32).

A level is a function of time in seconds that returns the sea level held along
that side, one value or one per cell from south to north or west to east. It is
how a wave maker feeds a tank. A held side fixes the depth outside it at the
level and takes the velocity from the outgoing Riemann invariant. Fixing the
level makes the side a node: a wave from inside that the level does not already
contain comes back upside down. That is right for a measured wave maker record
such as BP7's, which holds the reflections. Where the level lies below the bed,
the side is dry.

A `Nest` is how an ocean model or a coarser grid feeds a coastal grid. It wraps
a function of time that returns the level and the east and north velocity
outside the side, each one value or one per cell. The side radiates into that
sea, like an open side into a still one: the ghost takes the outgoing invariant
from inside and the incoming one from the outer level and normal velocity. A
wave the coarse grid carries comes in; a wave the fine grid makes, such as the
reflection from its own coast, leaves.

`Feed` and `cascade` nest a run in a coarser one this way:

```python
outer = Flood(coarse_grid, coarse_surface, sides="open")
feed = Feed(outer, fine_grid)
inner = Flood(fine_grid, fine_surface, sides=feed.sides())
cascade([outer, inner], [feed], until=9000.0, every=5.0)
```

A `Feed` samples the outer run half a fine cell outside each side of the inner
grid, bilinearly from wet outer cells only, and interpolates in time between its
records. A dry cell's `level` is its bed: averaging it with the sea next to it
puts water on the hill. Velocities are weighted by depth. Where no outer cell is
wet, the side gets a level far below the bed and is dry. The outer grid must
cover the inner one with a cell to spare. `cascade` advances each run in turn,
outer first, by `every` seconds, and each feed records after its outer run, so
the inner run always reads a record at or after its own time. The runs form a
tree: each feed's outer run is one of the runs before its inner one, so one
coarse run can feed several boxes and each box can feed a finer one. Pass one
feed per run after the first.

Do not nest through held levels. A held level sends every wave from inside back
upside down, so each fine box keeps its own coast's reflections and the error
grows at each level. On Okushiri, `Nest` sides pass the parent's maximum level
into each child grid with a mean difference below 0.2 m along every side.

`run(t)` advances to time `t` in seconds, with the largest stable steps. These
read the state:

| Property      | What it holds                                               |
| ------------- | ----------------------------------------------------------- |
| `depth`       | water depth, NaN where dry                                  |
| `discharge`   | east and north discharge per metre of width                 |
| `surface`     | water level, NaN where dry                                  |
| `level`       | water level where wet, bed where dry                        |
| `max_depth`   | deepest water each cell held so far                         |
| `max_surface` | highest level each cell held while wet, NaN where never wet |

`volume()` gives the water in the domain. With walls on every side it stays
constant to rounding.

## Equations

The unknowns are the depth h and the discharges hu and hv over a bed z, with
level w = h + z:

    ∂h/∂t  + ∂(hu)/∂x + ∂(hv)/∂y = 0
    ∂(hu)/∂t + ∂(hu² + gh²/2)/∂x + ∂(huv)/∂y = −gh ∂z/∂x − g n² u|u| / h^(1/3)
    ∂(hv)/∂t + ∂(huv)/∂x + ∂(hv² + gh²/2)/∂y = −gh ∂z/∂y − g n² v|u| / h^(1/3)

On a spherical grid a cell's east width is R cos φ Δλ at its own latitude, and
the faces north and south of it are measured at theirs. The equations leave out
the curvature and Coriolis terms. Over the minutes and kilometres of inundation
they are small next to the bed slope and the friction.

## Method

Each piece comes from a paper, and each paper solved a problem the plain scheme
has at the shore.

| Piece                                                   | Source                      | Why                                                                                                                                                                                       |
| ------------------------------------------------------- | --------------------------- | ----------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| Cell-centred finite volume, HLL flux                    | Toro (2001)                 | Conserves mass exactly and handles bores without oscillation.                                                                                                                             |
| Dry-bed wave speeds s = u ± 2√(gh) toward a dry side    | Toro (2001)                 | The front of water spreading onto dry land moves at u + 2√(gh), the Ritter speed.                                                                                                         |
| Hydrostatic reconstruction                              | Chen and Noelle (2017)      | Still water stays still over any bed, and depths stay positive. Audusse et al. (2004) hold water on a slope above a dry cell; Chen and Noelle let it run down.                            |
| Interface source split between the two cells            | Audusse et al. (2004)       | The reconstruction's pressure correction balances the bed source exactly.                                                                                                                 |
| Minmod slopes of h, w, u and v                          | van Leer (1979)             | Second order in space. Slopes of w keep the lake at rest; slopes of h keep depths positive near the shore. The sharper MC limiter overshoots the BP7 run-up by 14%, past the 10% allowed. |
| SSP Runge-Kutta of order two                            | Gottlieb and Shu (1998)     | Second order in time without new oscillations.                                                                                                                                            |
| Desingularised velocity u = 2h(hu) / (h² + max(h², ε²)) | Kurganov and Petrova (2007) | A cell a micron deep does not produce a huge velocity from rounding.                                                                                                                      |
| Implicit Manning step                                   | Liang and Marche (2009)     | Friction stays stable at any depth and cannot reverse the flow.                                                                                                                           |

The pressure gh²/2 on a cell's faces and the bed slope source are large and
almost cancel. The code never forms either: together they equal −gh times the
change of level across the cell, and that is what it adds. The result is the
same in exact arithmetic, and still water stays still to the last digit in
float32 too.

Three depth thresholds set what counts as water. Below `dry`, 1 μm by default, a
cell holds no discharge, and the friction step skips it: there h^(4/3) can
underflow to zero. `eps`, 1 mm, is the desingularisation depth. `wet`, 1 mm,
decides which cells count for `surface` and `max_surface`.

The time step is the CFL limit 0.45 over the fastest wave in any wet cell.

## Benchmarks

The tolerances are the NTHMP ones (NTHMP 2012): 5% for analytic cases, 10% for
laboratory and 20% for field data. The error is the one NTHMP uses for a
maximum: the difference over the measured peak. `test_flood.py` runs every row
marked test.

### Analytic

| Case                                                              | Result                                                                                | Test |
| ----------------------------------------------------------------- | ------------------------------------------------------------------------------------- | ---- |
| Lake at rest over a rough, partly dry bed                         | discharge and level error below 1e-10, in float64 and float32; both schemes and grids | yes  |
| Dam break onto a dry bed, Ritter (1892)                           | L1 depth error below 1%; the front within 3% of the exact position                    | yes  |
| Planar surface in a parabolic bowl, Thacker (1981)                | depth error below 3% after a quarter, half and whole period                           | yes  |
| BP1: solitary wave on a 1:19.85 beach, H/d 0.019 (Synolakis 1987) | profile maxima within 4.1% at t/τ 35 to 70; run-up within 5% of 2.831 √cot (H/d)^1.25 | yes  |

### Laboratory

BP4 is Synolakis's (1987) wave tank, with the beach of BP1 and 77 measured
run-ups. Manning n = 0.01 stands for the tank's smooth surface. Run-up is the
highest bed cell whose water ever exceeded 0.1% of the offshore depth.

| Cases                     | Mean run-up error |
| ------------------------- | ----------------: |
| H/d < 0.045, not breaking |              6.9% |
| H/d ≥ 0.045, breaking     |             10.5% |

The test runs H/d 0.018, 0.038 and 0.188. The profiles of the non-breaking case
H/d 0.0185 match within 10% at every time. The breaking case H/d 0.3 peaks 35%
high at t/τ 20: with no dispersion, the wave steepens and breaks early, and the
solver shows the breaking only as a bore.

BP7 is the 1:400 tank model of the Monai valley on Okushiri (Matsuyama and
Tanaka 2001). The measured wave enters as a held level at the west side; the
other sides are the tank walls. At dx 1.4 cm, the tank's own grid, and n = 0.01:

| Gauge        |    Tank |   Model | Error |
| ------------ | ------: | ------: | ----: |
| ch5, peak    | 3.69 cm | 3.40 cm |   −8% |
| ch7, peak    | 3.90 cm | 3.83 cm |   −2% |
| ch9, peak    | 4.54 cm | 4.24 cm |   −7% |
| Monai run-up | 8.75 cm | 8.17 cm |   −7% |

Each peak arrives within 0.2 s of the tank's. At dx 2.8 cm the gauges stay
within 9%, but run-up drops to 6.3 cm, 28% low: the valley is then only a few
cells wide. The test runs the 1.4 cm grid.

BP6 is the conical island of Briggs et al. (1995), a 7.2 m cone in a 32 cm
basin. At dx 2.5 cm and n = 0.01:

| Case | H/d   | Gauges in front and to the side | Lee gauge 22 | Mean run-up error |
| ---- | ----- | ------------------------------- | -----------: | ----------------: |
| A    | 0.045 | −14% to +9%                     |         +23% |    +24%, all high |
| B    | 0.096 | +5% to +10%                     |         +59% |         23%, high |
| C    | 0.181 | −4% to +8%                      |          −1% |          14%, low |

Arrivals agree within 0.6 s. The front of the island is right; the lee is not.
There the two halves of the wave wrap around the cone and meet. Liu et al.
(1995) found that these trapped waves depend on dispersion, which the
shallow-water equations leave out. The errors stay inside the field tolerance,
not the laboratory one, so BP6 is no test.

### Field

BP9 is the 1993 Hokkaido Nansei-oki tsunami on Okushiri. The HNO1993 uplift
raises the bed at t = 0. An 8" grid with open sides runs one hour, and the
nested grids run inside it: the 3" island grid for 40 minutes, then the 1" grids
of Aonae and the Monai valley and the 0.2" Monai grid for 25 minutes each.
Manning n = 0.025.

The benchmark's own description warns against reading it point by point. The
grids are badly aligned with each other and with the field points, and the tide
gauge records were digitized from a figure. Its objectives are qualitative, and
the points bear that out. On the 3" grid the Inaho points lie in 40 m of water,
and the east coast points lie a kilometre inland on 100 m hills. On the 1" Aonae
grid the town's points lie on high ground north of the spit, which the model
floods end to end. Of 168 run-up points, 95 have no wet cell within two cells. A
point-by-point score measures the coordinates, not the model.

| Objective                             |   Field |   Model | Error |
| ------------------------------------- | ------: | ------: | ----: |
| Monai valley run-up, 0.2" grid        |  31.7 m |  20.0 m |  −37% |
| Aonae spit                            | flooded | flooded |       |
| Aonae lighthouse cliff (Tsuji)        |  12.4 m |  15.6 m |  +26% |
| Esashi gauge, maximum                 |  0.93 m |  2.04 m | +119% |
| Iwanai gauge, maximum                 |  1.40 m |  1.71 m |  +22% |
| Tsuji places within 20%, 500 m radius |         | 4 of 17 |       |

GeoClaw, the NTHMP reference, scores 14 of its 19 coastal regions within 20%,
with gauge errors of 99% at Esashi and 59% at Iwanai (NTHMP 2012). The gauges
here err by about as much, high at both. Monai is the real gap: 20 m on the 0.2"
grid, 14 m on the 1" grid, so the valley run-up still grows with resolution, as
BP7 does between 2.8 and 1.4 cm. Run-up against Tsuji's place heights falls
short where the place lies more than 500 m from any wetted land, which is a
coordinate problem for at least Inaho, Aonae town and the east coast.

## Limits

- No dispersion. Short waves, the lee of islands and the shape of a breaking
  front need a Boussinesq model.
- No curvature or Coriolis terms. Use the leapfrog for the ocean.
- One uniform grid per run. Refinement is one-way nesting: each finer grid runs
  after its parent, fed by the parent's sea through `Nest` sides, and never
  feeds back.
- Breaking is a bore, not a turbulent front. Run-up of large breaking waves
  comes out about 10% low.

## Sources

- Audusse, E., Bouchut, F., Bristeau, M.-O., Klein, R. and Perthame, B. (2004).
  A fast and stable well-balanced scheme with hydrostatic reconstruction for
  shallow water flows. SIAM J. Sci. Comput. 25(6), 2050–2065.
- Briggs, M. J., Synolakis, C. E., Harkins, G. S. and Green, D. R. (1995).
  Laboratory experiments of tsunami runup on a circular island. Pure Appl.
  Geophys. 144, 569–593.
- Chen, G. and Noelle, S. (2017). A new hydrostatic reconstruction scheme based
  on subcell reconstructions. SIAM J. Numer. Anal. 55(2), 758–784.
- Gottlieb, S. and Shu, C.-W. (1998). Total variation diminishing Runge-Kutta
  schemes. Math. Comp. 67, 73–85.
- Kurganov, A. and Petrova, G. (2007). A second-order well-balanced positivity
  preserving central-upwind scheme for the Saint-Venant system. Commun. Math.
  Sci. 5(1), 133–160.
- Liang, Q. and Marche, F. (2009). Numerical resolution of well-balanced shallow
  water equations with complex source terms. Adv. Water Resour. 32, 873–884.
- Liu, P. L.-F., Cho, Y.-S., Briggs, M. J., Lu, U. and Synolakis, C. E. (1995).
  Runup of solitary waves on a circular island. J. Fluid Mech. 302, 259–285.
- NTHMP (2012). Proceedings and results of the 2011 NTHMP model benchmarking
  workshop. NOAA Special Report.
- Matsuyama, M. and Tanaka, H. (2001). An experimental study of the highest
  run-up height in the 1993 Hokkaido Nansei-oki earthquake tsunami. Proc.
  International Tsunami Symposium 2001, 879–889.
- Ritter, A. (1892). Die Fortpflanzung der Wasserwellen. Z. Ver. Deutsch. Ing.
  36, 947–954.
- Synolakis, C. E. (1987). The runup of solitary waves. J. Fluid Mech. 185,
  523–545.
- Thacker, W. C. (1981). Some exact solutions to the nonlinear shallow-water
  equations. J. Fluid Mech. 107, 499–508.
- Toro, E. F. (2001). Shock-capturing methods for free-surface shallow flows.
  Wiley.
- van Leer, B. (1979). Towards the ultimate conservative difference scheme V. J.
  Comput. Phys. 32, 101–136.
