# Worked events

`python -m tsunami.events` runs six Chilean and Peruvian earthquakes from every
source each one has. It compares every run with the NCEI tsunami database and
with the waveforms that DART buoys and IOC tide gauges recorded. The events live
in `tsunami/events/catalogue.py`.

| Event        | Mw  | Domain (lon, lat) | Hours | Waveforms                               |
| ------------ | --- | ----------------- | ----: | --------------------------------------- |
| lima1974     | 8.1 | 84-74 W, 18-8 S   |     3 | none                                    |
| chimbote1996 | 7.5 | 86-76 W, 14-5 S   |     3 | none                                    |
| pisco2007    | 8.0 | 88-69 W, 24-8 S   |     4 | DART 32401                              |
| maule2010    | 8.8 | 90-69 W, 42-10 S  |     5 | DART 32412, Talcahuano, Valparaíso, ... |
| iquique2014  | 8.2 | 80-69 W, 28-11 S  |     3 | DART 32401, 32402, Pisagua, Callao, ... |
| illapel2015  | 8.3 | 80-69 W, 38-24 S  |     3 | DART 32402, Coquimbo, Valparaíso, ...   |

No digital record of the 1974 or 1996 tsunami survives in the IOC archive, and
the IOC holds no Peruvian gauge for Pisco in 2007. Those events are scored on
the arrival times and heights that NCEI lists for Peruvian harbours, read from
the marigrams of the time.

## Run

```sh
python -m tsunami.events --bathymetry ETOPO_2022_v1_60s_N90W180_bed.nc
```

With no event names it runs all six. `--source` limits the sources, and `--step`
sets the grid in arc-minutes (1 by default). Downloads go to `--cache`, one
folder per event, and are reused: the USGS finite-fault file, the NCEI readings
and each record. Each run writes `--out/EVENT-SOURCE.json` and prints a markdown
table.

The sources are:

- `usgs`: the USGS finite-fault inversion published for the event. Lima and
  Chimbote predate them.
- `rectangle`: the single fault the legacy `tsdhn` pipeline uses. Its size and
  slip come from the magnitude through the Papazachos et al. (2004) relations,
  centred on the hypocentre with the event's catalogued strike, dip and rake.
  The slip assumes 40 GPa rigidity, or the event's own: Chimbote's is 20 GPa.
- `bodywave`: a slip inversion of teleseismic P waves by
  [bodywave](https://github.com/risinghq/bodywave), for events whose inversion
  ships in `tsunami/events/bodywave/`. Pisco's is the 60-cell inversion of
  bodywave's own worked event: Mw 8.11 and 5.9 m peak slip.
- `jimenez`: the slip models César Jiménez and coauthors published for the three
  Peruvian events, in `tsunami/events/jimenez/`. Each table is transcribed from
  its paper and cites it: Pisco from tsunami waveforms (Jiménez et al. 2014),
  Lima from tsunami and geodetic data jointly (Jiménez et al. 2023), Chimbote
  from tsunami waveforms (Jiménez, Calvo and Tavera 2015). Their rows place each
  subfault by the corner where its top edge starts, the convention of the DHN's
  `def_oka.f`, and `tsunami.source.read_corners` reads them.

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

These runs used ETOPO 2022 at 1 arc-minute, cut from
`model/bathy/pacific-etopo-60s.nc`. Heights are in centimetres and the lag is in
minutes, positive when the model is late.

| Event, gauge        | Record peak | USGS peak | USGS lag | USGS r | Rectangle peak | Rectangle r |
| ------------------- | ----------: | --------: | -------: | -----: | -------------: | ----------: |
| Pisco, DART 32401   |           8 |         5 |       -3 |   0.79 |              3 |        0.59 |
| Maule, DART 32412   |          25 |        17 |       -3 |   0.87 |             15 |        0.75 |
| Maule, Callao       |         -82 |        59 |       -3 |   0.86 |            -56 |        0.86 |
| Maule, Talcahuano   |         183 |      -645 |       -8 |   0.90 |          -1067 |        0.74 |
| Iquique, DART 32401 |          25 |        10 |       10 |   0.55 |             36 |        0.75 |
| Iquique, DART 32402 |           4 |         5 |       -1 |   0.63 |              6 |        0.48 |
| Iquique, Pisagua    |         220 |       162 |       -6 |   0.43 |            319 |        0.40 |
| Iquique, Matarani   |         -64 |        33 |       -6 |   0.25 |            -56 |        0.41 |
| Iquique, Callao     |         -17 |       -12 |        1 |   0.52 |             14 |        0.61 |
| Illapel, DART 32402 |          13 |        12 |       -3 |   0.66 |             11 |        0.55 |
| Illapel, Talcahuano |         -83 |        82 |       -7 |   0.90 |            119 |        0.85 |
| Illapel, Coquimbo   |         475 |       345 |        3 |   0.65 |            316 |        0.21 |

The USGS model fits the DART buoys better than the rectangle at four of the five
buoys. Its correlations run from 0.55 to 0.87, and its lags stay within three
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

### Peru

Jiménez's Pisco source fits the harbours better than the USGS model and the buoy
less well. At DART 32401 it peaks at 6 cm against 8 cm recorded and correlates
at 0.65 at a 4-minute lead, between the USGS model's 0.79 and the rectangle's
0.59. Against NCEI's harbour heights it is the closest of the four sources:

| Pisco 2007 gauge | NCEI | USGS | Rectangle | bodywave | Jiménez |
| ---------------- | ---: | ---: | --------: | -------: | ------: |
| Callao           |  108 |   65 |        61 |       30 |      77 |
| San Juan         |   67 |   61 |        39 |       80 |      95 |
| Arica            |   36 |   23 |        17 |       17 |      36 |
| Iquique          |   15 |    7 |         6 |        3 |       9 |
| Antofagasta      |   16 |   10 |         5 |        5 |      10 |

Its eight subfaults carry 24.8 m of slip over 45 km squares, 2.0e21 N m at 40
GPa, the USGS model's moment.

Lima 1974 and Chimbote 1996 cannot be scored at 1 arc-minute. Their gauges stand
in the source's near field, in cells a few metres deep:

| Event, gauge        | NCEI height | Rectangle | Jiménez | Observed arrival | Model arrival |
| ------------------- | ----------: | --------: | ------: | ---------------: | ------------: |
| Lima, Callao        |          92 |       272 |     319 |               26 |         10-12 |
| Chimbote, Chimbote  |         110 |       177 |     211 |               75 |         26-38 |
| Chimbote, Salaverry |          70 |        81 |     222 |               90 |         43-47 |

The observed arrivals are NCEI's for Chimbote and Jiménez's papers' for the
others. Callao's cell is 3.4 m deep, where the linear equations amplify the wave
three times past the record. Salaverry's nearest sea cell is 6.8 km from the
gauge. Jiménez's own runs give 133 cm at Callao at 32 minutes and Salaverry at
83 minutes. His 2023 Lima run used one 3.33" grid, about 100 m, over GEBCO plus
Navy soundings near the gauge. These events are the test for the nested harbour
grids, not for the source.

IOC's sea level archive holds no Peruvian record of 1974, 1996 or 2007. For
Iquique 2014 it holds Callao and Matarani, now in the table above. Both sources
time Callao within two minutes after two hours of travel.

### Rigidity

Rigidity changes only the rectangle, whose slip is the moment over rigidity and
area. In the linear equations every height scales with the slip, so the
waveforms keep their shape and correlation. The fit then picks a rigidity per
event, 40 GPa times the median of the recorded over the modelled heights:

| Event         | NCEI gauges | Best rigidity (GPa) | From the DARTs (GPa) |
| ------------- | ----------: | ------------------: | -------------------: |
| Lima 1974     |           1 |                  14 |                      |
| Chimbote 1996 |           3 |                  17 |                      |
| Pisco 2007    |           6 |                  79 |                  110 |
| Maule 2010    |          13 |                  26 |                   67 |
| Iquique 2014  |          15 |                  27 |               26, 27 |
| Illapel 2015  |          18 |                  43 |                   46 |

The values spread over a factor of eight, and Maule's gauges and buoy disagree
by a factor of 2.5. No rigidity fixes the rectangle. Its error is where the slip
sits, and a slip model fixes that. The default stays at 40 GPa. Chimbote keeps
20 GPa, the value Jiménez used for a slow, shallow rupture under sediment. Bilek
and Lay (1999) find rigidity falling sharply at shallow depth near the trench.

### Coast

`python -m tsunami.events.flood EVENT` carries an event onto land with the
nonlinear solver in [Flood](flood.md). It runs over ETOPO 2022 at 15
arc-seconds, about 460 m, inside the box `Coast` names in the catalogue. It
scores the tide gauges NCEI lists there and the post-tsunami survey marks.

```sh
python -m tsunami.events.flood pisco2007 --source jimenez \
    --bathymetry ETOPO_2022_v1_60s_N90W180_bed.nc \
    --etopo15 ETOPO_2022_v1_15s_N00W090_surface.nc \
              ETOPO_2022_v1_15s_S15W090_surface.nc \
    --dem Copernicus_DSM_COG_10_S12_00_W078_00_DEM.tif \
          Copernicus_DSM_COG_10_S13_00_W077_00_DEM.tif \
          Copernicus_DSM_COG_10_S13_00_W078_00_DEM.tif \
          Copernicus_DSM_COG_10_S14_00_W077_00_DEM.tif \
          Copernicus_DSM_COG_10_S15_00_W077_00_DEM.tif
```

With `--dem`, each port the coast lists (Callao, Chimbote and Paracas) gets two
nested grids: a 3" bay reaching 0.15 degrees past the port, and a 1" harbour
grid on the Copernicus GLO-30 cells, with ETOPO's depths where the DEM reads 0
m. The coast feeds the bay and the bay feeds the harbour, every 5 seconds,
through `Feed` sides. The DEM tiles must cover each port's box.

`--terrain` takes bare-earth tiles on the same cells, DeltaDTM, FABDEM or GEM-15
([Elevation models](inundation.md#elevation-models)), and their ground replaces
GLO-30's land in every harbour grid. GLO-30 measures the top of buildings and
trees.

The survey marks outside every port get nests of their own. Marks linked by a
chain of marks at most 0.1 degrees apart form one cluster. Its harbour grid
reaches 0.03 degrees past them and is named after the cluster's first mark.
Where the DEM tiles do not cover a cluster, its marks stay on the coast grid.
Each gauge and mark is scored on the finest grid that holds it, and the report
names that grid. Pisco's survey forms eight clusters and Chimbote's eight; the
example above lists the tiles Pisco's need, and Chimbote's need S09 to S11 at
W079 and S09 at W080.

The sea starts from the same filtered surface as the linear run, the bed moves
with the uplift, the friction is Manning 0.025 and every side is open. A gauge
reads the nearest cell at least 2 m deep. A survey mark takes the highest level
on land that flooded within 2 km of it, or, where none did, the peak level at
the nearest wet cell. Heights are in centimetres; a survey ratio is model over
measured.

| Event, source  | Gauge      | NCEI | Record | Model |
| -------------- | ---------- | ---: | -----: | ----: |
| Pisco, USGS    | Callao     |  108 |        |    45 |
| Pisco, USGS    | San Juan   |   67 |        |    31 |
| Pisco, Jiménez | Callao     |  108 |        |    48 |
| Pisco, Jiménez | San Juan   |   67 |        |    30 |
| Maule, USGS    | Talcahuano |  234 |    183 |   328 |
| Maule, USGS    | Valparaíso |  129 |    243 |   130 |
| Iquique, USGS  | Arica      |  201 |    195 |    80 |
| Iquique, USGS  | Pisagua    |  212 |    221 |   106 |
| Iquique, USGS  | Patache    |  166 |        |   129 |
| Iquique, USGS  | Iquique    |  180 |    179 |   151 |

| Event, source  | Marks | Median ratio | Within 1.5 times | Geometric mean |
| -------------- | ----: | -----------: | ---------------: | -------------: |
| Pisco, USGS    |    70 |         0.42 |              10% |           0.35 |
| Pisco, Jiménez |    70 |         0.59 |              40% |           0.59 |
| Maule, USGS    |    52 |         0.70 |              50% |           0.62 |
| Iquique, USGS  |    51 |         0.44 |               4% |           0.43 |

The model runs low almost everywhere. The source explains part of it: Jiménez's
Pisco model lifts the median ratio from 0.42 to 0.59 and the share within 1.5
times from 10% to 40%. The harbour gauges barely move with the source, which
points at the grid. A 460 m cell does not resolve a harbour basin or the last
kilometre of a beach, and most survey marks have no flooded cell within 2 km, so
they are scored on the sea offshore, before the shoaling that raises the wave at
the shore. Talcahuano is the exception: its bay rings at the 15" scale and the
model overshoots. These runs set the bar the harbour grids below have to clear.

### Harbours

Pisco 2007 from Jiménez's source, with `--dem`, against the same run on the 15"
coast alone. "Ports" nests Callao and Paracas only; "Clusters" adds the eight
cluster nests:

| Pisco, Jiménez   | Coast | Ports | Clusters |
| ---------------- | ----: | ----: | -------: |
| Callao gauge     |    48 |    59 |       59 |
| San Juan gauge   |    30 |    30 |       30 |
| Median ratio     |  0.59 |  0.77 |     0.87 |
| Within 1.5 times |   40% |   54% |      59% |
| Geometric mean   |  0.59 |  0.71 |     0.79 |
| On flooded land  |       |    50 |       65 |

With the cluster nests every mark is scored on a 1" grid. They split by grid:

| Grid                  | Marks | Median ratio | Within 1.5 times | On flooded land |
| --------------------- | ----: | -----------: | ---------------: | --------------: |
| Paracas               |    38 |         0.95 |              84% |              38 |
| Rancherio             |    10 |         0.55 |              30% |              10 |
| Chincha - Playa Lurín |     6 |         0.76 |              17% |               6 |
| Playa Pulpos          |     5 |         0.29 |               0% |               2 |
| Playa Sarapampa       |     4 |         0.69 |              50% |               4 |
| Cerro Azul            |     2 |         1.00 |             100% |               2 |
| Playa Chilca          |     2 |         0.63 |              50% |               0 |
| Callao                |     1 |         1.51 |               0% |               1 |
| Playa La Catedral     |     1 |         0.57 |               0% |               1 |
| Playa Iguana          |     1 |         0.38 |               0% |               1 |

- **The 1" grid fixes the run-up near Paracas.** Every Paracas mark lies on land
  the run flooded, and their heights match the survey: Pisco's own mark reads
  2.24 m against 2.19 m.
- **The cluster nests lift the rest, but not to Paracas's level.** In the ports
  run, 24 marks sat on the coast grid at a median of 0.50, and only 4 of them on
  flooded land. On their own 1" grids, 27 of the 32 marks outside Paracas lie on
  flooded land. The run still reads low at Rancherio, at 0.55, and at Playa
  Pulpos, at 0.29. Playa Pulpos holds the marks along Lima's southern beaches,
  from Chorrillos to Lurín, and three of its five see no flooded cell within 2
  km. The coast grid carries the wave to these nests, so a height it loses
  offshore is not recovered on the 1" grid.
- **The harbour gauge does not follow.** Callao rises from 48 to 59 cm, peaking
  at 52 minutes, against NCEI's 108 cm. San Juan stays on the coast grid and
  does not change. The marks along Lima's southern beaches also read low, so the
  missing height is likely a wave the source or the coast grid does not carry to
  the bay. The 59 cm is the first wave, at the gauge on every grid, and nothing
  later rises higher. Published runs share the gap: Jiménez's 2014 linear run
  fits Callao worst of his gauges, and Ioualalen and others (2013) fit it only
  with a dispersive model on a 300 m grid over Navy charts. Without dispersion
  their run also falls short from the second wave on. The record's spectrum
  peaks at about 11 and 21 minutes, and their 300 m run carries both, so those
  periods come from bay or shelf shapes a 300 m grid resolves.

The ports run took 2 h 30 min on zeus, on about five cores, and peaked at 1.2
GB. The clusters run, with ten nests of two grids each, took about 11 hours on
poseidon's four cores.

Lima 1974 and Chimbote 1996 from Jiménez's source, with the same nests, against
the linear runs above (heights in cm, peak times in minutes):

| Event, gauge        | NCEI | Linear | Nested | Grid            | Nested peak |
| ------------------- | ---: | -----: | -----: | --------------- | ----------: |
| Lima, Callao        |   92 |    319 |    268 | Callao, 1"      |          72 |
| Chimbote, Chimbote  |  110 |    211 |     74 | Chimbote 1"     |          67 |
| Chimbote, Salaverry |   70 |    222 |    130 | Las Delicias 3" |          88 |

With the cluster nests every Chimbote mark is scored on a 1" grid:

|                  | Ports | Clusters |
| ---------------- | ----: | -------: |
| Median ratio     |  0.97 |     1.08 |
| Within 1.5 times |   42% |      58% |
| Geometric mean   |       |     0.92 |
| On flooded land  |    23 |       36 |

| Grid                             | Marks | Median ratio | Within 1.5 times | On flooded land |
| -------------------------------- | ----: | -----------: | ---------------: | --------------: |
| Chimbote                         |    10 |         1.09 |              90% |              10 |
| Coishco III, Street, Fish Market |    10 |         1.79 |              40% |              10 |
| Playa Chimus                     |     6 |         0.96 |              83% |               6 |
| Huarmey                          |     4 |         0.57 |              25% |               4 |
| Bocana de Chao II                |     2 |         1.13 |             100% |               2 |
| Las Delicias II                  |     2 |         0.58 |               0% |               2 |
| La Posa Huanchaco                |     2 |         0.14 |               0% |               0 |
| Balnearia Tomborero              |     1 |         0.24 |               0% |               1 |
| El Carmelo I                     |     1 |         1.06 |             100% |               1 |

- **Chimbote matches where the 1" grid reaches.** Nine of the port's ten marks
  fall within 1.5 times of the survey. The gauge drops from 211 cm to 74 cm
  against 110 cm. In the ports run the coast grid flooded none of its 15 marks;
  on the cluster nests 36 of all 38 marks lie on flooded land, and the median
  moves from 0.97 to 1.08.
- **The clusters err both ways.** Coishco, north of Chimbote bay, reads high at
  1.79. Huarmey and Las Delicias read low, near 0.58, and the two La Posa
  Huanchaco marks see no flood at all. Salaverry's gauge now sits on the Las
  Delicias nest and rises from 114 cm to 130 cm, against 70 cm observed; its
  nearest sea cell was 6.8 km away on the coast grid, so neither number is a
  fair read of the gauge.
- **Lima still reads three times high.** The harbour grid takes Callao from 319
  cm to 268 cm, against NCEI's 92 cm and Jiménez's 133 cm. The 268 cm crest
  comes at 72 minutes, but the first wave is already high: 214 cm at 28 minutes
  on the 1" grid and 200 cm on the 15" coast, against 93 cm observed at 26
  minutes. The timing holds and the height does not, on every grid, so the
  harbour grid is not the cause. Two causes remain. The source lifts the
  seafloor 2.23 m at most, against the 1.79 m Jiménez reports for the same
  subfaults; no reading of the subfault corner closes that gap. And every
  published fit at Callao used Navy soundings at 100 m or finer, which are not
  public. Even with them, Jiménez reads 43% high and notes that the gauge sits
  in a small artificial basin where reflections and resonance dominate after the
  first period. NCEI holds no run-up marks for Lima 1974, only tide gauges, and
  Callao is the one in Peru, so the event scores no marks.

Lima took 1 h 15 min and Chimbote's ports run 1 h 30 min, run side by side on
zeus; each peaked at 1.1 to 1.2 GB. Chimbote's clusters run took 3 h 31 min on
about six of zeus's cores and peaked at 3.6 GB.

### Misfits

Three results above stood out: Pisco's Callao gauge at about half the record,
Coishco reading 1.79 times high, and Pisco's marks south of Paracas and along
Lima's beaches reading low. This section records what each turned out to be.
Each test ran once on a scratch copy and changed no code.

**Callao is the gauge cell, not missing height.** GeoClaw 5.14, from
[clawpack](https://github.com/clawpack), ran Pisco from Jiménez's source over
the same ETOPO and GLO-30 grids, with probes from the slope to the gauge. At
five probes from 21 m to 1,500 m deep, our solver with GeoClaw's MC limiter
reads within 8% of GeoClaw:

| Probe            | Depth   | Ours, MC | GeoClaw | Linear |
| ---------------- | ------- | -------: | ------: | -----: |
| 77.25 W, 12.08 S | 21 m    |     0.75 |    0.76 |   0.81 |
| 77.40 W, 12.10 S | 127 m   |     0.42 |    0.42 |   0.44 |
| 77.60 W, 12.20 S | 272 m   |     0.28 |    0.27 |   0.29 |
| 77.90 W, 12.40 S | 1,504 m |     0.18 |    0.18 |   0.19 |
| 76.80 W, 13.20 S | 200 m   |     0.59 |    0.55 |   0.59 |

Heights are peak metres; "Linear" is the linear solver on the same grids.
GeoClaw reports sea level, which sits 1 to 5 cm under a reading from the
starting level. The gap is at the gauge. NCEI places it on a cell 0.63 m deep in
the 1" grid, where GeoClaw reads 0.91 m and ours 0.78 to 0.85 m. Our score reads
the nearest cell at least 2 m deep, where GeoClaw reads 0.65 m and ours 0.59 m.
The record peaks at 1.04 m, or 0.74 m with the swell removed, at about 54
minutes, between the two cells. A 1" grid cannot place the pier, so the gauge
depth is uncertain by metres and so is the model height.

Two causes were ruled out on the way. Dispersion: GeoClaw without it already
reaches 0.91 m at the gauge cell, so a Boussinesq run would not close a gap. The
limiter: MC lifts our first-wave peaks by 1% to 9% over minmod, but fails the
Monai valley run-up by one cell from θ = 1.5 up, and θ = 1.25 gains only 2% to
5%. The solver keeps minmod and the gauge keeps its 2 m rule, since a shallower
cell can dry in a trough.

**Coishco is the 2 km radius.** A mark takes the highest flooded level within 2
km. In the Coishco cluster that carries the 5.0 m peak at the Coishco wall onto
Puerto Santa's marks 2 km north. The same run scored at a smaller radius:

| Coishco cluster, 10 marks | Median ratio | Within 1.5 times |
| ------------------------- | -----------: | ---------------: |
| Within 2 km               |         1.79 |              40% |
| Within 1 km               |         1.13 |              60% |
| Within 300 m              |         1.01 |              67% |
| Nearest flooded cell      |         0.92 |              70% |

Within 300 m Puerto Santa reads 1.69 to 1.72 m against 1.68 to 2.68 m surveyed.
Two street marks at Coishco, the fish market and the pumphouse, still read 4.4
to 5.0 m against 2.2 to 2.6 m. They lie within 100 m of the wall mark, which the
survey puts at 4.7 m and the model matches, so the survey varies twofold inside
three 1" cells there.

The radius moves other clusters the other way. Chimbote's own cluster reads 1.09
at 2 km and 0.65 at 300 m, because its La Posa marks are run-up on slopes the 1"
grid floods less far than the survey. Over all marks the share within 1.5 times
barely moves:

| All marks    | 2 km median | 2 km within 1.5 | 1 km median | 1 km within 1.5 |
| ------------ | ----------: | --------------: | ----------: | --------------: |
| Chimbote, 38 |        1.08 |             61% |        0.96 |             60% |
| Pisco, 70    |        0.89 |             62% |        0.78 |             64% |

Pisco's figures count the marks with flooded land in reach: 65 at 2 km and 61 at
1 km. The score keeps 2 km. A smaller radius trades a high cluster for low ones
and does not change how many marks fit.

**Pisco's low marks stay low under an InSAR source.** Rancherio reads 0.55 on
its own 1" nest, so the grid is not what holds it down. To test the source, the
same run used Sladen et al. (2010)'s slip model, which InSAR, GPS and
teleseismic waves constrain (104 slipping subfaults, 9.9 m peak, Mw 7.9 at 40
GPa). Scored within 2 km:

| Cluster           | Marks | Jiménez median | Sladen median | Sladen within 1.5 |
| ----------------- | ----: | -------------: | ------------: | ----------------: |
| Paracas           |    38 |           0.95 |          1.08 |               87% |
| Rancherio         |    10 |           0.55 |          0.35 |               10% |
| Playa La Catedral |     1 |           0.57 |          0.44 |                0% |
| Playa Iguana      |     1 |           0.38 |          0.23 |                0% |
| Playa Pulpos      |     2 |           0.27 |          0.24 |                0% |
| All marks         |    63 |           0.89 |          0.80 |               59% |

Sladen puts more slip south, near Paracas, and less under the coast to the
north. Paracas improves a little and every cluster north of it falls, Callao's
gauge from 0.59 m to 0.40 m. Neither published source lifts Rancherio, Tunga or
Lima's beaches, so the run keeps Jiménez's. What both sources miss there is
local: three of Playa Pulpos' five marks have no flooded cell within 2 km, so
the 1" GLO-30 grid does not reach the surveyed run-up on those beaches.

**Bare earth does not lift them either.** The same Jiménez run, with each
bare-earth model in place of GLO-30's land, scored within 2 km:

| Cluster         | Marks | GLO-30 | DeltaDTM | FABDEM | GEM-15 |
| --------------- | ----: | -----: | -------: | -----: | -----: |
| Paracas         |    38 |   0.95 |     0.95 |   0.91 |   0.95 |
| Rancherio       |    10 |   0.55 |     0.55 |   0.55 |   0.55 |
| Playa Sarapampa |     4 |   0.69 |     0.63 |   0.61 |   0.56 |
| Playa Pulpos    |     5 |   0.27 |     0.30 |      - |   0.24 |
| All marks       |    70 |   0.89 |     0.90 |   0.90 |   0.89 |
| Within 1.5      |       |    62% |      62% |    65% |    66% |

A dash means no mark had a flooded cell within 2 km. The coast from Pisco to
Lima is bare desert, so removing buildings and trees changes little, and the
share of marks within 1.5 times moves by four points at most. At Rancherio the
water next to the shore already peaks at 1.6 to 2.3 m against 3 to 5.7 m
surveyed: the wave arrives too low, before any land model matters.

### Coriolis

The model leaves out the Coriolis force. Its effect grows with the Coriolis
parameter times the wave period, which is 0.06 for a 20-minute wave at 20 S. A
run of Iquique 2014 with the force added to the momentum equations moved no
gauge's correlation by more than 0.02 and no peak by more than 1.2 cm, for both
the USGS model and the rectangle. The model keeps leaving it out.
