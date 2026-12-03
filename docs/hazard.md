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

The zone runs 640 km along strike 323° from (76.9 W, 14.6 S), dips 15° and
reaches 200 km down dip. It splits into 20 km by 10 km subfaults, 32 along
strike and 20 down dip, grouped into eight 80 km sections. Section 1 is the
southern end.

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
| 7.5 |           0.18 |        0.50 |      38 |      0.19 |   0.48 |   0.66 |
| 7.9 |           0.68 |        1.98 |      40 |      0.76 |   1.92 |   2.60 |
| 8.2 |           1.63 |        3.54 |      42 |      1.81 |   3.80 |   5.80 |
| 8.5 |           2.89 |        4.99 |      43 |      3.41 |   5.82 |   9.06 |
| 8.6 |           4.25 |        6.13 |      43 |      5.12 |   7.83 |  12.08 |
| 8.8 |           5.77 |        6.97 |      43 |      6.74 |  10.16 |  13.74 |
| 8.9 |           6.63 |        7.47 |      43 |      7.87 |  11.86 |  17.90 |
| 9.0 |           7.64 |        7.86 |     109 |      9.15 |  14.48 |  20.00 |

Exceedance in per cent. "Per rupture" is their eq. 11. "In 50 years" is the
share of catalogues in which some rupture reaches the height.

| Port       | Slip    | ≥ 0.3 m | ≥ 1 m | ≥ 2 m | ≥ 4 m | ≥ 8 m | ≥ 0.3 m in 50 y | ≥ 1 m in 50 y | ≥ 2 m in 50 y | ≥ 4 m in 50 y | ≥ 8 m in 50 y |
| ---------- | ------- | ------: | ----: | ----: | ----: | ----: | --------------: | ------------: | ------------: | ------------: | ------------: |
| Chimbote   | uniform |    61.1 |  19.3 |  12.1 |   2.6 |   0.0 |            74.0 |          32.3 |          20.5 |           4.5 |           0.1 |
| Chimbote   | KL      |    61.1 |  19.9 |  12.4 |   5.0 |   0.4 |            74.1 |          33.2 |          21.1 |           8.5 |           0.6 |
| Huacho     | uniform |    60.4 |  38.7 |  20.5 |   8.0 |   0.1 |            76.6 |          59.5 |          34.1 |          13.7 |           0.1 |
| Huacho     | KL      |    62.4 |  40.4 |  24.0 |  10.6 |   1.1 |            77.2 |          61.3 |          39.5 |          17.9 |           1.8 |
| Callao     | uniform |    58.4 |  34.7 |  16.0 |   3.2 |   0.0 |            75.4 |          54.4 |          26.9 |           5.4 |           0.0 |
| Callao     | KL      |    59.7 |  35.9 |  18.7 |   5.0 |   0.2 |            75.9 |          56.1 |          31.0 |           8.5 |           0.3 |
| Chorrillos | uniform |    63.8 |  37.0 |  17.8 |   5.4 |   0.0 |            76.8 |          56.0 |          29.6 |           9.2 |           0.0 |
| Chorrillos | KL      |    65.0 |  38.8 |  21.1 |   7.4 |   0.6 |            77.4 |          58.3 |          34.7 |          12.7 |           1.0 |
| Pisco      | uniform |    45.8 |  22.0 |   9.1 |   2.0 |   0.2 |            63.8 |          35.0 |          15.3 |           3.5 |           0.3 |
| Pisco      | KL      |    48.5 |  21.6 |   9.6 |   2.6 |   0.3 |            66.3 |          34.5 |          16.1 |           4.5 |           0.5 |

`hazard.json` holds the peaks for every port and size.

## Against Davila et al. (2025)

Occurrence agrees. Their Fig. 12(b) puts ruptures of Mw 8.8 and above under 2%.
Here they are 1.67% of ruptures. A 50-year catalogue holds an Mw 8.8 rupture
2.4% of the time, and a larger one under 0.5%.

Chorrillos peaks agree. At their offshore gauges M1 and M2, ruptures of Mw 8.8
and above give at most 8 m, in the first wave 30 to 40 minutes after the
earthquake, and waves over 4 m two hours later (their Fig. 14). With uniform
slip the highest peak here is 7.0 to 7.9 m at 43 minutes. For Mw 9.0 the highest
comes at 109 minutes.

Exceedance differs in what it measures. Their time-dependent hazard curves at
the shoreline points P1 and P2 give about 40% for 0.3 m and 15% for 2 m. Their
time-independent curves give 50% and 25%, 10 points higher. Here eq. 11 gives
64% and 18% at Chorrillos. Three things separate the numbers:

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
little: at Chorrillos the KL median is 5% to 20% above the uniform median for
each size. The tail grows. For Mw 8.8 the 95th percentile is 10.2 m against a
uniform highest of 7.0 m. The KL maximum reaches 20 m for Mw 9.0.

That tail sets the rare heights. At Chorrillos the 50-year chance of 4 m goes
from 9.2% to 12.7%, and of 8 m from 0.0% to 1.0%. At Huacho 8 m goes from 0.1%
to 1.8%. Below 2 m, small ruptures dominate and slip shape changes little.
Uniform slip therefore underestimates the rare, large heights a port plans for.

## Limits

- Heights are linear sea surface at a 1′ cell, not inundation depth. They ignore
  the nonlinear terms, friction and the run-up a nested grid resolves.
- The zone is one plane at 15° dip, and rupture is instantaneous.
- The catalogues start from the gaps reached in 2024.

## References

Davila, C., Estrada, M., Ceferino, L., Morales, J., Garcia, F. and Koshimura, S.
(2025). Probabilistic tsunami hazard assessment based on time and space
dependent rupture analysis of the central Peruvian subduction zone. J. Disaster
Res., 20(6), 922-935. doi:10.20965/jdr.2025.p0922.

LeVeque, R. J., Waagan, K., González, F. I., Rim, D. and Lin, G. (2016).
Generating random earthquake events for probabilistic tsunami hazard assessment.
Pure Appl. Geophys., 173, 3671-3692.
