# Tsunami

Tsunami simulates tsunamis from earthquake source parameters. Researchers use it
to estimate source dimensions, port arrival times and wave propagation across
the Pacific Ocean, and to flood a coast of Peru on the elevation model they
pick, from the `tsdhn` command line or a web app. The model grid covers the
Pacific from 60°S to 65°N, and the web form takes epicentres from 60°S to 61°N.
The 17 report ports are on the coast of Peru and at Arica.

## Install

Install the pinned tools and the Python packages, then download the model data:

```sh
mise install
mise run install
uv run tsdhn assets install
```

`uv run tsdhn doctor` reports whether the model data resolves.

## Example

```sh
uv run tsdhn calc --mw 8.0 --lat -20.5 --lon -70.5
```

```text
                 Source parameters
┌──────────────────────┬───────────────────────────┐
│ Rupture length (km)  │ 162.18                    │
│ Rupture width (km)   │ 70.79                     │
│ Dislocation (m)      │ 2.741                     │
│ Seismic moment (N.m) │ 1.259e+21                 │
│ Azimuth (deg)        │ 358.0                     │
│ Dip (deg)            │ 14.0                      │
│ Coast distance (km)  │ 115.5                     │
│ Epicenter location   │ mar                       │
│ Tsunami warning      │ Genera un tsunami pequeño │
└──────────────────────┴───────────────────────────┘
           Tsunami arrival times
┏━━━━━━━━━━━━┳━━━━━━━━━━━━━┳━━━━━━━━━━━━━━━┓
┃ Port       ┃ Arrival     ┃ Distance (km) ┃
┡━━━━━━━━━━━━╇━━━━━━━━━━━━━╇━━━━━━━━━━━━━━━┩
│ La Cruz    │ 02:56 23Oct │        2170.3 │
│ Talara     │ 02:53 23Oct │        2120.1 │
│ Paita      │ 02:48 23Oct │        2062.0 │
│ Pimentel   │ 02:30 23Oct │        1828.1 │
│ Salaverry  │ 02:16 23Oct │        1641.0 │
│ Chimbote   │ 02:08 23Oct │        1539.8 │
│ Huarmey    │ 01:59 23Oct │        1420.4 │
│ Huacho     │ 01:50 23Oct │        1290.5 │
│ Callao     │ 01:41 23Oct │        1176.4 │
│ Cerro Azul │ 01:31 23Oct │        1046.6 │
│ Pisco      │ 01:25 23Oct │         965.4 │
│ San Juan   │ 01:09 23Oct │         755.0 │
│ Atico      │ 00:49 23Oct │         582.1 │
│ Camana     │ 00:41 23Oct │         485.0 │
│ Matarani   │ 00:36 23Oct │         424.3 │
│ Ilo        │ 00:28 23Oct │         329.8 │
│ Arica      │ 00:19 23Oct │         225.8 │
└────────────┴─────────────┴───────────────┘
```

`calc` is an estimate that needs no services. `tsdhn run` runs the full
pipeline: fault plane, seafloor deformation, wave propagation and the report
maps, into `jobs/<timestamp>`. The web app and its workers run the same pipeline
for many users.

```sh
uv run tsdhn run --mw 8.0 --lat -20.5 --lon -70.5
```

## Features

- The Python engine calculates source parameters, propagates the tsunami and
  writes fixed-format maps, station reports and checkpoints.
- The CLI installs versioned model data, checks external tools, previews a
  calculation and runs the pipeline.
- A run can continue onto the land of Chimbote, Callao, Chorrillos or Pisco on
  1″ cells, with our own nonlinear solver and a pickable elevation model.
- The web app signs researchers in, queues their simulations, shows progress and
  serves output downloads.
- Workers on any host claim simulations from the web app, resume interrupted
  work and upload finished files through it.
- The parity package compares selected Python results with saved MATLAB and
  Fortran results.

## Learn more

- [Manual](docs/readme.md): the science, flooding a coast, operations and tests.
- [Contributing](.github/contributing.md): set up, check and change the code.
