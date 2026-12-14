# Hazard

`python -m tsunami.hazard` estimates how often tsunamis from the central Peru
subduction zone reach given heights at five ports in the next 50 years. It
follows the time-dependent model of Davila et al. (2025) for the earthquakes and
adds Karhunen-Loève stochastic slip (LeVeque et al. 2016) to each rupture. The
code lives in `tsunami/hazard/` and `tsunami/stochastic.py`.

## Run

```sh
python -m tsunami.hazard --bathymetry ETOPO_2022_v1_60s_N90W180_bed.nc \
  --greens zone-60s.greens --workers 7
```

The first run computes the record of a metre of slip on each of the zone's 640
subfaults, three hours long on a 1′ grid, and saves the records in the file
`--greens` names. Every later run reads that file.

On a 4-core Core i5-6500 with four workers, the Green's functions took 2.5
minutes ([Performance](performance.md)). The rest took 21 s: the catalogues, 100
slip models for each of 433 scenarios, and the exceedance counts. The catalogues
are vectorised random draws. Each slip model is a matrix product with the saved
records, because the linear equations make a gauge's record linear in slip.
`--workers` splits the cores between processes. `--runs`, `--years`,
`--realizations` and `--terms` set the sizes below. The run writes
`--out/hazard.json` and prints the tables.

## Model

The zone runs 640 km along strike 323° from (76.9 W, 14.6 S) and reaches 200 km
of interface down dip. It splits into 20 km by 10 km subfaults, 32 along strike
and 20 down dip, grouped into eight 80 km sections. Section 1 is the southern
end.

The subfaults lie on the Slab2 interface (Hayes et al. 2018). Each column starts
at the trench and steps 10 km along the slab, so a subfault takes the slab's
depth and dip at its place: 6° to 8° near the trench, 22° at the deep edge, 9 km
deep in the top row and 64 km in the bottom one.
`python -m tsunami.hazard.slab GRID` rebuilds `tsunami/hazard/slab.csv` from the
Slab2 South America depth grid (`sam_slab2_dep_02.23.18.grd`).

A single 15° plane, the earlier model, puts the shallow subfaults too deep and
the deep ones too shallow. Against Slab2 it raises the uniform-slip median
Chorrillos peak by 10% to 12% from Mw 8.2 up, and the 50-year chance of 4 m
there from 4.8% to 9.2%. A Green's functions file records the geometry it was
computed for, and the run refuses one computed for another: delete it to
recompute.

Earthquakes follow their sec. 3.1.1. Each section's time between ruptures
follows a Brownian passage time distribution, with Table 1's mean recurrence,
aperiodicity and the years since its last rupture in 2024. That gives each
section a yearly probability (their eq. 2). A Gaussian copula with a 400 km
correlation length makes neighbouring sections rupture together (their eq. 5).
Neighbours that rupture in one year form one rupture. Each run simulates
1,000,000 catalogues of 50 years.

A rupture of one to eight sections takes Table 2's width, slip and Mw. It slides
down dip in 10 km steps across its 200 km, so the 36 feasible ruptures make 433
scenarios. Each rupture in a catalogue takes one of its positions down dip, each
equally likely.

The study has a uniform slip for each scenario. The stochastic version draws 100
slip models for each scenario with the same moment. Log-slip is a Gaussian field
with a coefficient of variation of 0.5. Its correlation lengths are 0.4 of the
rupture's length and width, and slip tapers to zero at the deep edge. The
expansion keeps its 20 largest modes.

The five ports are gauges on the 1′ grid. Each sits in the nearest wet cell, 3
to 13 m deep and within 3 km of the listed point:

| Port       | Lon    | Lat    |
| ---------- | ------ | ------ |
| Chimbote   | 78.60W | 9.08S  |
| Huacho     | 77.62W | 11.12S |
| Callao     | 77.17W | 12.07S |
| Chorrillos | 77.03W | 12.18S |
| Pisco      | 76.28W | 13.80S |

## Results

The 1,000,000 catalogues hold 1,719,425 ruptures.

| Sections |  Mw | Share of ruptures (%) | At least one in 50 years (%) |
| -------: | --: | --------------------: | ---------------------------: |
|        1 | 7.5 |                 45.62 |                        53.20 |
|        2 | 7.9 |                 23.76 |                        34.94 |
|        3 | 8.2 |                 15.79 |                        24.99 |
|        4 | 8.5 |                  8.61 |                        14.42 |
|        5 | 8.6 |                  4.54 |                         7.77 |
|        6 | 8.8 |                  1.42 |                         2.44 |
|        7 | 8.9 |                  0.16 |                         0.28 |
|        8 | 9.0 |                  0.09 |                         0.15 |

Peaks at Chorrillos, in metres of sea surface, with the minutes after the origin
of the highest uniform-slip peak:

|  Mw | Uniform median | Uniform max | Minutes | KL median | KL p95 | KL max |
| --: | -------------: | ----------: | ------: | --------: | -----: | -----: |
| 7.5 |           0.17 |        0.48 |      39 |      0.18 |   0.46 |   0.61 |
| 7.9 |           0.69 |        1.81 |     143 |      0.75 |   1.74 |   2.41 |
| 8.2 |           1.46 |        3.15 |     141 |      1.68 |   3.43 |   4.79 |
| 8.5 |           2.60 |        4.28 |      43 |      3.02 |   5.02 |   6.99 |
| 8.6 |           3.81 |        4.84 |      44 |      4.39 |   6.68 |   9.22 |
| 8.8 |           5.21 |        6.07 |     140 |      5.79 |   8.56 |  12.16 |
| 8.9 |           5.96 |        6.66 |     108 |      6.72 |   9.83 |  15.48 |
| 9.0 |           6.97 |        7.29 |     109 |      7.47 |  11.16 |  16.80 |

Exceedance in per cent. "Per rupture" is their eq. 11. "In 50 years" is the
share of catalogues in which some rupture reaches the height.

| Port       | Slip    | ≥ 0.3 m | ≥ 1 m | ≥ 2 m | ≥ 4 m | ≥ 8 m | ≥ 0.3 m in 50 y | ≥ 1 m in 50 y | ≥ 2 m in 50 y | ≥ 4 m in 50 y | ≥ 8 m in 50 y |
| ---------- | ------- | ------: | ----: | ----: | ----: | ----: | --------------: | ------------: | ------------: | ------------: | ------------: |
| Chimbote   | uniform |    62.2 |  20.7 |  12.2 |   1.7 |   0.0 |            74.8 |          34.3 |          20.7 |           3.0 |           0.0 |
| Chimbote   | KL      |    63.1 |  21.8 |  12.2 |   4.0 |   0.2 |            75.5 |          35.7 |          20.8 |           6.8 |           0.4 |
| Huacho     | uniform |    60.8 |  37.9 |  18.5 |   3.9 |   0.0 |            76.6 |          58.6 |          30.8 |           6.6 |           0.0 |
| Huacho     | KL      |    61.4 |  38.9 |  21.9 |   7.3 |   0.3 |            76.7 |          59.6 |          36.1 |          12.5 |           0.5 |
| Callao     | uniform |    57.8 |  32.5 |  14.7 |   2.7 |   0.0 |            75.2 |          51.3 |          24.7 |           4.6 |           0.0 |
| Callao     | KL      |    57.9 |  33.8 |  16.8 |   3.7 |   0.1 |            75.0 |          53.2 |          28.0 |           6.3 |           0.1 |
| Chorrillos | uniform |    63.0 |  36.1 |  16.1 |   2.8 |   0.0 |            76.5 |          54.8 |          27.0 |           4.8 |           0.0 |
| Chorrillos | KL      |    64.0 |  37.6 |  18.9 |   5.1 |   0.2 |            77.0 |          56.8 |          31.3 |           8.7 |           0.4 |
| Pisco      | uniform |    45.8 |  21.3 |   9.3 |   2.4 |   0.1 |            63.7 |          33.9 |          15.6 |           4.1 |           0.2 |
| Pisco      | KL      |    46.9 |  21.9 |   9.9 |   2.6 |   0.3 |            64.8 |          35.0 |          16.6 |           4.4 |           0.5 |

`hazard.json` holds the peaks for every port and size.

## Against Davila et al. (2025)

Occurrence agrees. Their Fig. 12(b) puts ruptures of Mw 8.8 and above under 2%.
Here they are 1.67% of ruptures. A 50-year catalogue holds an Mw 8.8 rupture
2.4% of the time, and a larger one under 0.5%.

Chorrillos peaks agree. At their offshore gauges M1 and M2, ruptures of Mw 8.8
and above give at most 8 m, in the first wave 30 to 40 minutes after the
earthquake, and waves over 4 m two hours later (their Fig. 14). With uniform
slip the highest peak here for Mw 8.8 and above is 6.1 to 7.3 m, 108 to 140
minutes after the earthquake. It is one of the later waves, not the first.

Exceedance differs in what it measures. Their time-dependent hazard curves at
the shoreline points P1 and P2 give about 40% for 0.3 m and 15% for 2 m. Their
time-independent curves give 50% and 25%, 10 points higher. Here eq. 11 gives
63% and 16% at Chorrillos. Three things separate the numbers:

- They use inundation depth on land, from TUNAMI-N2 nested down to 15 m cells.
  Here the gauge records sea-surface height in a 1′ cell 9 m deep, 2.7 km from
  the listed point. Depth on land is height minus ground elevation, so small
  tsunamis that do not cross the shore still count here at 0.3 m. A 1′ cell also
  misses the shoaling and resonance of the bay, which raise the large heights.
  Their largest scenario floods 2.5 km inland to 10.1 m deep.
- Eq. 11 is the chance for one rupture drawn from the simulated mix, not a
  50-year probability. Most catalogues hold several ruptures. The chance that
  some rupture in 50 years reaches the height is higher: 77% for 0.3 m and 30%
  for 2 m at Chorrillos.
- Their time-independent model, built from Gutenberg-Richter on historical
  magnitudes (their sec. 3.1.2), is not reproduced here.

## Stochastic slip

Uniform slip spreads a rupture's moment evenly. Stochastic slip puts it in
patches, and a patch near a port raises the peak there. The medians move a
little: at Chorrillos the KL median is 4% to 16% above the uniform median for
each size. The tail grows. For Mw 8.8 the 95th percentile is 8.6 m against a
uniform highest of 6.1 m. The KL maximum reaches 16.8 m for Mw 9.0.

That tail sets the rare heights. At Chorrillos the 50-year chance of 4 m goes
from 4.8% to 8.7%, and of 8 m from 0.0% to 0.4%. At Huacho 4 m goes from 6.6% to
12.5%. Below 2 m, small ruptures dominate and slip shape changes little. Uniform
slip therefore underestimates the rare, large heights a port plans for.

### Against DART records

A check of the slip spread asks whether real earthquakes fall inside it. For
four Chilean and Peruvian earthquakes, 100 KL slips with the USGS finite-fault
moment run over the subfaults where USGS put more than a tenth of its largest
slip. Each slip's peak at the DART buoy comes from Green's functions on the 1′
grid.

| Earthquake   | DART  | Observed (m) | USGS slip (m) | KL p10 | KL p50 | KL p90 | Observed percentile |
| ------------ | ----- | -----------: | ------------: | -----: | -----: | -----: | ------------------: |
| Pisco 2007   | 32401 |        0.082 |         0.049 |  0.039 |  0.048 |  0.055 |                 100 |
| Maule 2010   | 32412 |        0.255 |         0.174 |  0.128 |  0.146 |  0.183 |                 100 |
| Iquique 2014 | 32401 |        0.250 |         0.101 |  0.101 |  0.117 |  0.142 |                 100 |
| Iquique 2014 | 32402 |        0.038 |         0.047 |  0.041 |  0.046 |  0.051 |                   0 |
| Illapel 2015 | 32402 |        0.130 |         0.116 |  0.097 |  0.109 |  0.131 |                  89 |

The KL median lands on the USGS slip's peak, so the expansion keeps the moment
where USGS put it. The buoys do not: three of five records lie above every slip
drawn and one below every slip. Only Illapel falls between the 10th and 90th
percentiles, at the 89th. The spread from slip shape alone, the 10th to 90th
percentile within 25% of the median, is narrower than the gap between the USGS
models and the sea. That gap lies in the source model or in the 1′ propagation,
and this check cannot tell which: the USGS models fit seismic waves, not the
sea. Spreading the same moment over the whole USGS grid instead of its rupture
lowers the KL median by 20% to 50%, so the rupture area matters as much as the
pattern inside it.

For the hazard this means the KL tail is a lower bound. A real Mw 8.8 can sit
above the 95th percentile of the slips drawn for it.

## Scaling laws

A forecast from a magnitude alone needs a rupture length and width, and the
published laws disagree. This sweep places one uniform-slip rupture of each law
at every position on the zone, with slip from the moment at 40 GPa rigidity, and
reads the linear peak at Callao and Chorrillos from the zone's Green's
functions. Lengths and widths round to whole subfaults.

|  Mw | Law        | Length × width (km) | Slip (m) | Callao max | Chorrillos max | Callao median | Chorrillos median |
| --: | ---------- | ------------------: | -------: | ---------: | -------------: | ------------: | ----------------: |
| 8.0 | Papazachos |            160 × 70 |      2.8 |       2.09 |           2.99 |          0.80 |              1.26 |
| 8.0 | Strasser   |            160 × 80 |      2.5 |       1.94 |           2.70 |          0.78 |              1.19 |
| 8.5 | Papazachos |           300 × 100 |      5.9 |       5.08 |           6.49 |          3.72 |              4.90 |
| 8.5 | Strasser   |           320 × 130 |      4.3 |       3.75 |           4.68 |          2.80 |              3.44 |
| 8.5 | Blaser     |           300 × 110 |      5.4 |       4.50 |           5.73 |          3.39 |              4.46 |
| 8.5 | Davila     |           320 × 100 |      4.8 |       4.19 |           5.16 |          3.18 |              4.02 |
| 9.0 | Papazachos |           580 × 140 |     12.3 |       8.86 |          11.48 |          7.35 |              8.68 |
| 9.0 | Strasser   |           620 × 190 |      8.4 |       5.43 |           6.29 |          5.05 |              5.87 |
| 9.0 | Blaser     |           580 × 190 |      9.0 |       6.17 |           7.90 |          5.74 |              6.85 |
| 9.0 | Davila     |           640 × 150 |     10.8 |       7.16 |           9.07 |          6.60 |              7.13 |

At Mw 8.0 the laws agree within 11%; Blaser gives the same cells as Papazachos.
From Mw 8.5 up they do not. The highest Chorrillos peak spans 4.7 to 6.5 m at Mw
8.5 and 6.3 to 11.5 m at Mw 9.0, a spread of 40% to 80%. Width drives it: the
same moment on a narrower fault means more slip, so Papazachos, the narrowest,
gives the highest peaks and Strasser, the widest, the lowest. Davila's Table 2
sits between them.

A spread that size is larger than what separates uniform from stochastic slip in
the median. So from Mw 8.5 the site's forecast runs both ends, Papazachos and
Strasser, and gives each station's height as a range. The maps, the records and
the levels with tide come from Papazachos, the high end, which errs on the safe
side for a warning. For a Mw 9.0 off Lima on the 1' grid, the range is 6.1 to
11.9 m at Callao and 0.7 to 1.2 m at Arica.

The coefficients, log₁₀ of km against Mw:

| Law                                  | Length           | Width            | Source of the numbers                                      |
| ------------------------------------ | ---------------- | ---------------- | ---------------------------------------------------------- |
| Papazachos et al. (2004), eq. 11, 13 | 0.55 Mw − 2.19   | 0.31 Mw − 0.63   | the paper                                                  |
| Strasser et al. (2010), interface    | 0.585 Mw − 2.477 | 0.351 Mw − 0.882 | Geoscience Australia's rptha code; OpenQuake's areas match |
| Blaser et al. (2010), thrust         | 0.57 Mw − 2.37   | 0.46 Mw − 1.86   | MudPy                                                      |

The Strasser and Blaser papers are paywalled, so their values come from the
codes that implement them, not from the tables.

## Limits

- Heights are linear sea surface at a 1′ cell, not inundation depth. They ignore
  the nonlinear terms, friction and the run-up a nested grid resolves.
- Subfaults follow Slab2's depth and dip but keep one strike, 323°, and rupture
  is instantaneous.
- The catalogues start from the gaps reached in 2024.

## References

Davila, C., Estrada, M., Ceferino, L., Morales, J., Garcia, F. and Koshimura, S.
(2025). Probabilistic tsunami hazard assessment based on time and space
dependent rupture analysis of the central Peruvian subduction zone. J. Disaster
Res., 20(6), 922-935. doi:10.20965/jdr.2025.p0922.

Hayes, G. P., Moore, G. L., Portner, D. E., Hearne, M., Flamme, H., Furtney, M.
and Smoczyk, G. M. (2018). Slab2, a comprehensive subduction zone geometry
model. Science, 362(6410), 58-61. doi:10.1126/science.aat4723. Grid:
doi:10.5066/F7PV6JNV.

Blaser, L., Krüger, F., Ohrnberger, M. and Scherbaum, F. (2010). Scaling
relations of earthquake source parameter estimates with special focus on
subduction environment. Bull. Seismol. Soc. Am., 100(6), 2914-2926.

LeVeque, R. J., Waagan, K., González, F. I., Rim, D. and Lin, G. (2016).
Generating random earthquake events for probabilistic tsunami hazard assessment.
Pure Appl. Geophys., 173, 3671-3692.

Papazachos, B. C., Scordilis, E. M., Panagiotopoulos, D. G., Papazachos, C. B.
and Karakaisis, G. F. (2004). Global relations between seismic fault parameters
and moment magnitude of earthquakes. Bull. Geol. Soc. Greece, 36, 1482-1489.

Strasser, F. O., Arango, M. C. and Bommer, J. J. (2010). Scaling of the source
dimensions of interface and intraslab subduction-zone earthquakes with moment
magnitude. Seismol. Res. Lett., 81(6), 941-950.
