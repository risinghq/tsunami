# Worked events

`python -m tsunami.events` runs four Chilean and Peruvian earthquakes from two
sources each, and Pisco from a third. It compares every run with the NCEI
tsunami database and with the waveforms that DART buoys and IOC tide gauges
recorded. The events live in `tsunami/events/catalogue.py`.

| Event       | Mw  | Domain (lon, lat) | Hours | Waveforms                               |
| ----------- | --- | ----------------- | ----: | --------------------------------------- |
| pisco2007   | 8.0 | 88-69 W, 24-8 S   |     4 | DART 32401                              |
| maule2010   | 8.8 | 90-69 W, 42-10 S  |     5 | DART 32412, Talcahuano, Valparaíso, ... |
| iquique2014 | 8.2 | 80-69 W, 28-15 S  |     3 | DART 32401, 32402, Pisagua, Iquique,... |
| illapel2015 | 8.3 | 80-69 W, 38-24 S  |     3 | DART 32402, Coquimbo, Valparaíso, ...   |

## Run

```sh
python -m tsunami.events --bathymetry ETOPO_2022_v1_60s_N90W180_bed.nc
```

With no event names it runs all four. `--source` limits the sources, and
`--step` sets the grid in arc-minutes (1 by default). Downloads go to `--cache`,
one folder per event, and are reused: the USGS finite-fault file, the NCEI
readings and each record. Each run writes `--out/EVENT-SOURCE.json` and prints a
markdown table.

The sources are:

- `usgs`: the USGS finite-fault inversion published for the event.
- `rectangle`: the single fault the legacy `tsdhn` pipeline uses. Its size and
  slip come from the magnitude through the Papazachos et al. (2004) relations,
  centred on the hypocentre with the event's catalogued strike, dip and rake.
- `bodywave`: a slip inversion of teleseismic P waves by
  [bodywave](https://github.com/totallynotdavid/bodywave), for events whose
  inversion ships in `tsunami/events/bodywave/`. Pisco's is the 60-cell
  inversion of bodywave's own worked event: Mw 8.11 and 5.9 m peak slip.

## Comparison

A record is cut to two days on each side of the origin. The tide is fitted
outside the event's hours and subtracted. A tide gauge stands on the coast and a
DART on the sea floor, and both move with the ground at the origin, so the model
at a gauge is the sea from its level at the origin. The comparison starts ten
minutes before the model's first wave of 1 cm at the gauge. A DART pressure
record carries the earthquake's seismic waves for its first minutes. These
spikes reach 70 cm at DART 32401 in 2014, and none of them is tsunami. The model
is shifted by up to ten minutes for the best correlation. The table gives that
lag, the correlation and the RMS misfit at that lag.

## Results

These runs used ETOPO 2022 at 1 arc-minute. Heights are in centimetres and the
lag is in minutes, positive when the model is late.

| Event, gauge        | Record peak | USGS peak | USGS lag | USGS r | Rectangle peak | Rectangle r |
| ------------------- | ----------: | --------: | -------: | -----: | -------------: | ----------: |
| Pisco, DART 32401   |           8 |         5 |       -3 |   0.79 |              3 |        0.59 |
| Maule, DART 32412   |          25 |        17 |       -3 |   0.87 |             15 |        0.75 |
| Maule, Callao       |         -82 |        59 |       -3 |   0.86 |            -56 |        0.86 |
| Maule, Talcahuano   |         183 |      -645 |       -8 |   0.90 |          -1067 |        0.74 |
| Iquique, DART 32401 |          25 |        10 |       10 |   0.56 |             36 |        0.75 |
| Iquique, DART 32402 |           4 |         5 |       -1 |   0.63 |              6 |        0.48 |
| Iquique, Pisagua    |         220 |       162 |       -6 |   0.43 |            319 |        0.40 |
| Illapel, DART 32402 |          13 |        12 |       -3 |   0.66 |             11 |        0.55 |
| Illapel, Talcahuano |         -83 |        82 |       -7 |   0.90 |            119 |        0.85 |
| Illapel, Coquimbo   |         475 |       345 |        3 |   0.65 |            316 |        0.21 |

The USGS model fits the DART buoys better than the rectangle at four of the five
buoys. Its correlations run from 0.56 to 0.87, and its lags stay within three
minutes except at DART 32401 in 2014, the buoy nearest the Iquique rupture. It
is the one buoy where the rectangle fits better, at 0.75. The USGS peaks fall
short of the records at every buoy but one, by 10 to 60%.

At harbour gauges the timing holds but the heights do not. Talcahuano and Callao
correlate at 0.86 to 0.90. A gauge cell at 1 arc-minute spans 1.8 km, and the
nearest sea cell is often 1 to 11 m deep. The linear equations then amplify the
wave without bound: Talcahuano swings 645 cm against 183 cm recorded, and Juan
Fernández reaches 820 cm against 12 cm in the NCEI database. Heights at a
harbour need a nested fine grid and the nonlinear terms. The JSON keeps each
gauge's cell depth so this can be read off.

bodywave's Pisco slip fits DART 32401 worst of the three sources. Its model
peaks at 3 cm against 8 cm recorded, its largest swing is a trough, and it
correlates at 0.51 only at the full ten-minute shift. The USGS model reaches
0.79 at a 3-minute lag. bodywave centres its plane on the catalogue hypocentre
at 39 km, and its slip-weighted centre lies 14 km deeper and 50 km closer to the
coast than the USGS model's. Less of the uplift is under deep water, and the
DART sees less. Teleseismic P waves fix the moment and the timing of the rupture
but resolve its depth poorly. The tsunami record resolves the offshore extent,
so the two belong in one inversion; `tsunami.greens` gives the tsunami's half of
it.

`python -m tsunami.events.joint` writes that half for bodywave's plane: DART
32401's record of a metre of slip on each cell, and the record itself less its
mean over the window. The two-day tidal fit leaves 2 cm of offset there, which
no slip can fit. bodywave then fits the P waves and the buoy together, the buoy
weighted against an average station. The buoy's record peaks at 5.6 cm once its
mean is off.

| Buoy weight |   Mw | Rake | P variance | Buoy r | Buoy peak (cm) |
| ----------: | ---: | ---: | ---------: | -----: | -------------: |
|           0 | 8.11 |   59 |      0.273 |   0.36 |            2.6 |
|           1 | 8.11 |   59 |      0.276 |   0.53 |            2.1 |
|           3 | 8.14 |   60 |      0.301 |   0.73 |            3.1 |
|          10 | 8.17 |   59 |      0.380 |   0.77 |            4.0 |

At weight 3 the moment rises to 2.05e21 N m, near the USGS Mww of 2.24e21, and
the buoy's correlation doubles while the P misfit grows by a tenth. Weight 10
raises the moment to 2.30e21 N m but adds little at the buoy and costs the P fit
40%. Every weight leaves the modelled peak below three quarters of the record's.

Gauges inside the source area show a model arrival of a few minutes, once the
uplift under them starts to move: Pisagua and Iquique in 2014, Talcahuano and
Valparaíso in 2010.

For Maule, the model's first wave of 1 cm reaches the northern Chilean gauges 20
to 90 minutes before NCEI's arrival time. Arica gets it at 154 against 214
minutes, and Antofagasta at 102 against 187. The model's wave crosses deep water
at the shallow-water speed, so its time is plausible. Each NCEI time is an
arrival read from the gauge, and a reader may have marked a later, larger wave.
The cause is open. Dispersion and the elastic load of the water make an observed
wave late (Watada et al. 2014), by up to about 15 minutes across the Pacific and
by a few minutes at these distances, not 100. `tsunami.phase.delay` applies the
compressibility and elastic part of that correction to a model series. A
30-minute wave after three hours over 4 km of ocean comes about 1.5 minutes
later.
