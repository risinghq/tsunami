# tsunami

`tsunami` turns an earthquake source into the sea-surface uplift that starts a
tsunami and propagates it across an ocean cut from GEBCO or ETOPO to gauges
anywhere. A source is a list of rectangular subfaults. Okada's half-space
solution gives each one's seafloor displacement, and the sum over the list is
the source's. Units are SI: metres, degrees and seconds.

## Sources

Build the subfault list from what you know about the earthquake:

- `Subfault(...)` places one rectangle by its centre, mechanism, size and slip.
- `scaling_rectangle(mw, lon, lat, depth, strike, dip, rake)` sizes one
  rectangle from the magnitude with the Papazachos et al. (2004) subduction
  relations.
- `read_fsp(path)` reads a finite-fault model in the SRCMOD `.fsp` format, as
  the USGS publishes for large earthquakes.
- `read_bodywave(event, report)` reads a slip inversion by
  [bodywave](https://github.com/risinghq/bodywave).

## Uplift

```python
from pathlib import Path

import numpy as np

from tsunami.source import deformation, horizontal_uplift, kajiura_filter, read_fsp

subfaults = read_fsp(Path("complete_inversion.fsp"))
lon = np.linspace(-79.0, -74.0, 301)
lat = np.linspace(-16.0, -11.0, 301)
seafloor = deformation(subfaults, lon, lat)

# depth: water depth in metres on the same grid, positive at sea.
uplift = horizontal_uplift(seafloor, depth, lon, lat)
surface = kajiura_filter(uplift, depth, lon, lat)
```

`deformation` returns east, north and up displacement with shape
`(len(lat), len(lon))`. `horizontal_uplift` adds the water a sloping seafloor
pushes up as it moves sideways (Tanioka and Satake 1996). `kajiura_filter`
smooths the seafloor uplift through the water column (Kajiura 1963), which
matters when a source is narrow next to the water depth.

`write_dtopo(path, lon, lat, uplift)` writes a seafloor uplift as a
[GeoClaw](https://www.clawpack.org/dtopo.html) `dtopo_type 3` file, for the
GeoClaw runs [Chorrillos](../../docs/chorrillos.md) compares with. Pass the
seafloor uplift, with the horizontal term if wanted, not the Kajiura-filtered
surface: GeoClaw moves the water above the seafloor itself.

## Propagation

```python
from tsunami.domain import read_elevation
from tsunami.gauges import Gauge
from tsunami.propagation import propagate

# The Pacific at 4 arc-minutes, across the antimeridian.
grid = read_elevation(Path("GEBCO_2024.nc"), 120.0, -70.0, -60.0, 60.0, step=4 / 60)
seafloor = deformation(subfaults, grid.lon, grid.lat)
uplift = horizontal_uplift(seafloor, grid.depth, grid.lon, grid.lat)
gauges = [Gauge("Callao", -77.17, -12.05), Gauge("DART 32412", -86.39, -17.98)]
result = propagate(grid, uplift, 24 * 3600.0, gauges)
```

`read_elevation` reads only the window from a
[GEBCO grid](https://www.gebco.net/data-products/gridded-bathymetry-data) or an
[ETOPO 2022 grid](https://www.ncei.noaa.gov/products/etopo-global-relief-model)
in NetCDF and averages it down to `step` degrees, a whole multiple of the file's
own spacing. The window runs east from `west` to `east`, so a Pacific domain
crosses the antimeridian without a jump.

A gauge records the nearest sea cell; a harbour gauge on a land cell of a coarse
grid moves to the closest sea cell within three cells. `result.placements` holds
the cell each gauge used and its distance from it.

`propagate` solves the linear shallow-water equations on the sphere with the
staggered leapfrog scheme of TUNAMI-F1, which the DHN model also uses. The coast
reflects and the domain's edges let a wave out. It returns the gauge series
every `interval` seconds, the highest elevation of each cell and the time the
elevation first passed `threshold` metres.

## Observations

```python
from tsunami.observations import compare, dart_url, detide, fetch, read_dart, utc

# result: a propagate run whose second gauge sits at DART 32401.
origin = utc("2007-08-15T23:40:57")
dart = read_dart(fetch(dart_url("32401", 2007), Path("obs/32401t2007.txt.gz")))
dart = dart.window(utc("2007-08-14"), utc("2007-08-17"))
wave = detide(dart, exclude=(origin, utc("2007-08-16T06:00")))
observed = (wave.seconds_since(origin), wave.height)
fit = compare(*observed, result.time, result.gauges[:, 1], 0.0, 4 * 3600.0)
```

`read_dart` reads an NDBC DART buoy's year of water-column height. Where the
buoy recorded an instant at more than one rate, the finest wins, and 9999 gaps
drop out. `read_ioc` reads one sensor of a tide gauge from the
[IOC monitoring facility](https://www.ioc-sealevelmonitoring.org), which keeps
one- to five-minute readings; UHSLC's hourly products cannot resolve a tsunami.
`read_readings` takes the tide-gauge and DART readings of an event from the NCEI
tsunami database: arrival, largest height and period. `fetch` downloads a file
once to the path given and reuses it after.

`detide` fits a mean, a trend and the tidal constituents the record's length
separates, leaving the tsunami's window out of the fit, and subtracts them.
`compare` puts both waveforms on one time grid and returns the arrival and peak
of each, the lag that best aligns the model with the observation, and the
correlation and RMS misfit at that lag.

## Strong motion

```python
from tsunami.observations import fetch
from tsunami.strongmotion import (
    EVENTS,
    STATIONS,
    events_query,
    motion,
    read_events,
    read_record,
    read_stations,
    record_url,
    rotd50,
    stations_query,
)

event = read_events(fetch(EVENTS, Path("sm/2026.json"), query=events_query(2026)))[0]
stations = read_stations(
    fetch(STATIONS, Path(f"sm/{event.number}.json"), query=stations_query(event))
)
record = read_record(
    fetch(record_url(event, stations[0]), Path(f"sm/{stations[0].channel}.txt"))
)
peaks = {
    name: motion(series, record.step) for name, series in record.components.items()
}
psa = rotd50(record.north, record.east, record.step)  # at spectra.PERIODS
```

`read_events` and `read_stations` read the answers of
[ACELDAT](https://www.igp.gob.pe/servicios/aceldat-peru/), IGP's service over
the national accelerometer network, which lists the M4.5 and larger events it
has processed. `read_record` reads one station's corrected three-component
acceleration in m/s².

`motion` high-passes a component at 0.1 Hz with a zero-phase Butterworth filter,
padded as Boore (2005) prescribes, and integrates it. It returns PGA, PGV, PGD,
the Arias intensity, the cumulative absolute velocity and the 5–95% significant
duration. `spectrum` gives the 5%-damped pseudo-spectral acceleration of one
component and `rotd50` the median over azimuth of the two horizontals (Boore
2010). The oscillator steps exactly for acceleration that is linear between
samples, and a period shorter than 20 samples is computed on a band-limited
resampling. For event 20260847, PGA agrees with Table 1 of IGP's report on 21 of
24 components. On the other three, IGP's figure comes from a window of the
trace, and a later peak outside it is larger. The spectra agree with pyrotd
within 1%.

### Shaking maps

```python
from tsunami.strongmotion import observe, read_record, regime, shakemap, write

records = [read_record(path) for path in Path("sm").glob("*.txt")]
kind = regime(event.lon, event.lat, event.depth)
shaking = shakemap(event, kind, [observe(r) for r in records])
write(shaking, Path("maps/20260847"))  # then: tidemap render map.json -o map.png
```

`shakemap` predicts the geometric-mean horizontal PGA, or PSA with `period=`,
from Zhao et al. (2006). That one model covers crustal, interface and intraslab
events. It matches OpenQuake's ZHAO06 verification tables within 0.4%. The
distance is from the hypocentre, which is all IGP reports.

`regime` compares the hypocentre with the top of the Nazca slab from Slab2
(Hayes et al. 2018), as Garcia et al. (2012) do for ShakeMap. An event more than
15 km above the slab, or where there is no slab, is crustal. One within 15 km of
it and no deeper than 60 km is interface. The rest are intraslab.
`scripts/slab2_peru.py` cuts the Slab2 grid to the 0.1° table the package ships,
which covers 86-64° W and 24° S-4° N.

The stations then condition the map as USGS ShakeMap does (Worden et al. 2018).
The mean residual shifts the whole map, shrunk toward zero when there are few
stations. What is left at each station is kriged over the Jayaram and Baker
(2009) correlation, about 8.5 km for PGA. Every cell is rock at Vs30 760 m/s,
because Peru has no Vs30 map. The region reaches as far as the median PGA stays
above 0.014 m/s², and it widens to hold every station.

`write` writes the median in m/s² and its ln sigma as tidemap grids, a GeoJSON
file of each station's observed and predicted value, and for PGA the intensity
grid (Worden et al. 2012, as ShakeMap applies it) with a `map.json` for tidemap.
For event 20260847 (M4.6, 15 km), the model overpredicts all eight stations by a
median factor of 1.7. The event term absorbs most of it.

## Far-field phase

```python
from tsunami.phase import delay

# The model reached DART 32412 after 5.5 hours over about 4 km of ocean.
corrected = delay(result.time, result.gauges[:, 1], 5.5 * 3600.0, 4000.0)
```

`propagate` carries every period at `sqrt(g h)` over a rigid floor, so a distant
gauge sees the model's wave early. Water compressed by its own weight slows
every period by `g h / (4 a²)`, 0.44% over 4 km (Watada 2013). The floor sags
under the wave's load, which slows long periods most: by another 0.6% at a
30-minute period and 3% at three hours over 6 km (Tsai et al. 2013; Abdolali et
al. 2019). `speed_ratio(period, depth)` gives the combined ratio to `sqrt(g h)`,
with the floor a half-space of PREM's lower crust. `delay` shifts each frequency
of a model series by the time it loses over the path, after Watada et al.
(2014). Pass the travel time from the run and the path's typical depth. The
water's own frequency dispersion and the change in the earth's gravity are left
out.

## Green's functions

```python
from tsunami.greens import fit_slip, greens

# One propagation per subfault, each with a metre of slip.
unit = greens(grid, subfaults, 4 * 3600.0, gauges)
# observed: (samples, gauges) on unit.time, NaN where a gauge has no record.
slip = fit_slip(unit, observed, damping=0.01)
records = unit.synthetic(slip)
```

Okada's solution, the horizontal term, the Kajiura filter and the linear
shallow-water equations are all linear in slip. A gauge's record of a source is
then the sum over its subfaults of slip times the record of a metre of slip on
that subfault alone. `greens` runs each subfault alone and returns that matrix,
`heights`, with shape (samples, gauges, subfaults). `synthetic` of a slip model
equals a `propagate` run of it. Rake and rupture time stay at each subfault's
own.

`fit_slip` finds the non-negative slip whose synthetic best fits the records, in
the manner of Satake (1987). `damping`, in metres of sea surface per metre of
slip, shrinks the slip where the records cannot tell subfaults apart. A joint
inversion with seismic waveforms stacks `heights` under the seismic Green's
functions of the same subfaults.

`initial.surface(grid, subfaults)` gives the sea-surface uplift a source lifts
on a propagation grid, with the horizontal term and the Kajiura filter, as the
worked events and `greens` use it.

## Forecast

```sh
python -m tsunami.scenario --mw 8.0 --lon -76.6 --lat -13.4 --depth 39 \
  --strike 328 --dip 18 --stations stations.json \
  --bathymetry ETOPO_2022_v1_60s_N90W180_bed.nc --out forecast
```

A forecast takes what an early-warning form gives: magnitude, epicentre, depth
in km, and the fault plane. `scaling_rectangle` sizes the source. The domain
covers the source and every station in `stations.json` (a list of `name`, `lon`
and `lat`) with 5° of sea around them, across the antimeridian when that is the
short way. Its step is the finest multiple of the file's own whose grid fits 2.5
million cells: 1' for the Peruvian margin, 4' for Japan to Peru. The run lasts
until the first wave could reach the farthest station at 198 m/s, the long-wave
speed over 4 km of ocean, plus three hours for the shelf and edge waves that
often bring the largest wave on the Peruvian coast (Ioualalen et al. 2013). A
station more than three cells from the sea is skipped.

The output is data for an interactive map, not a picture:

- `zmax.u16` and `arrival.u16`: the highest sea in metres and the first time it
  passed 1 cm, in seconds. Each is little-endian unsigned 16-bit, in rows from
  north to south, and 65535 marks land or no wave.
- `zmax.json` and `arrival.json`: the bounds of the cell centres, the shape, and
  the `scale` that turns a value into metres or seconds.
- `frames.i8` and `frames.json`: the sea surface at most 120 times, at least 5
  minutes apart, on every n-th row and column so a frame holds at most 150 000
  cells. A signed byte b is `sign(b) * scale * (b / 127)²` metres, and -128
  marks land. The square root spends the bytes on the small waves far from the
  source rather than on the metres over it.
- `stations.json`: the sample times and, for each station, its cell, its record
  from its level at the origin, its arrival and its peak. From Mw 8.5, `range`
  holds its lowest and highest peak over the rupture sizes of Papazachos et al.
  (2004) and Strasser et al. (2010), at the cost of a second propagation; below
  that it is null. Everything else comes from the Papazachos rupture.

For the 2007 Pisco earthquake the forecast runs 4.6 hours on a 1' grid of 1.9
million cells in a minute on one core. It gives Callao 0.89 m at 22 minutes,
where the gauge read 1.08 m, and Arica 0.20 m, where it read 0.36 m.

## Worked events

`python -m tsunami.events --bathymetry ETOPO.nc` runs the 2007 Pisco, 2010
Maule, 2014 Iquique and 2015 Illapel earthquakes from their USGS models and from
the legacy rectangle, and Pisco also from bodywave's slip inversion. It compares
each with the NCEI readings and the recorded waveforms.
[Worked events](../../docs/events.md) gives the results.

## Inundation

`tsunami.flood` solves the nonlinear shallow-water equations with wetting and
drying, and `tsunami.inundation` nests it from the 1′ ocean down to 1″ cells of
one coast's land. [Flood](../../docs/flood.md) covers the solver and
[Inundation](../../docs/inundation.md) a coast's run.

## Checks

The tests compare `okada` with Okada's (1985) Table 2 and with the uplift of the
`tsdhn` deform step, and read a USGS model of the 2007 Pisco earthquake and a
bodywave inversion. `propagate` matches the `tsdhn` solver's maximum heights
within 1 mm, carries a crest east and north at the shallow-water speed at 40°S,
and lets a wave leave through the edges to within 10% of a domain wide enough
that nothing comes back. It passes the two basic benchmarks of NOAA's tsunami
model standards (Synolakis et al. 2007): a basin walled by land, with a shelf
and an island, keeps its displaced volume to rounding over three hours, and
halving the cell brings a Gaussian hump on a flat sea closer to its exact
solution, within 2%. The run-up benchmarks need a moving shoreline, which
`tsunami.flood` gives ([Flood](../../docs/flood.md#benchmarks)). `write_dtopo`
writes a file that reads back as GeoClaw reads it, and `speed_ratio` gives
Watada's 0.44% over 4 km and the elastic slowdown Abdolali et al. report from 5
to 180 minutes. The synthetic of three subfaults' Green's functions equals a run
of their slip to 1e-9 of its peak, and `fit_slip` recovers that slip to 15 cm
from records with 1% noise and a gap. The observation readers run on DART
32401's and the NCEI database's records of the 2007 Pisco tsunami, and `detide`
recovers a wave under a six-constituent tide to within 1 cm from 30 days of
record and 2 cm from 3 days.
