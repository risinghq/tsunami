# tsunami

`tsunami` turns an earthquake source into the sea-surface uplift that starts a
tsunami and propagates it across an ocean cut from GEBCO to gauges anywhere. A
source is a list of rectangular subfaults. Okada's half-space solution gives
each one's seafloor displacement, and the sum over the list is the source's.
Units are SI: metres, degrees and seconds.

## Sources

Build the subfault list from what you know about the earthquake:

- `Subfault(...)` places one rectangle by its centre, mechanism, size and slip.
- `scaling_rectangle(mw, lon, lat, depth, strike, dip, rake)` sizes one
  rectangle from the magnitude with the Papazachos et al. (2004) subduction
  relations.
- `read_fsp(path)` reads a finite-fault model in the SRCMOD `.fsp` format, as
  the USGS publishes for large earthquakes.
- `read_bodywave(event, report)` reads a slip inversion by
  [bodywave](https://github.com/totallynotdavid/bodywave).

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

## Propagation

```python
from tsunami.domain import read_gebco
from tsunami.gauges import Gauge
from tsunami.propagation import propagate

# The Pacific at 4 arc-minutes, across the antimeridian.
grid = read_gebco(Path("GEBCO_2024.nc"), 120.0, -70.0, -60.0, 60.0, step=4 / 60)
seafloor = deformation(subfaults, grid.lon, grid.lat)
uplift = horizontal_uplift(seafloor, grid.depth, grid.lon, grid.lat)
gauges = [Gauge("Callao", -77.17, -12.05), Gauge("DART 32412", -86.39, -17.98)]
result = propagate(grid, uplift, 24 * 3600.0, gauges)
```

`read_gebco` reads only the window from a
[GEBCO grid](https://www.gebco.net/data-products/gridded-bathymetry-data) in its
NetCDF format and averages it down to `step` degrees, a whole multiple of the
file's own 15 arc-seconds. The window runs east from `west` to `east`, so a
Pacific domain crosses the antimeridian without a jump.

A gauge records the nearest sea cell; a harbour gauge on a land cell of a coarse
grid moves to the closest sea cell within three cells. `result.placements` holds
the cell each gauge used and its distance from it.

`propagate` solves the linear shallow-water equations on the sphere with the
staggered leapfrog scheme of TUNAMI-N1, which the DHN model also uses. The coast
reflects and the domain's edges let a wave out. It returns the gauge series
every `interval` seconds, the highest elevation of each cell and the time the
elevation first passed `threshold` metres.

## Checks

The tests compare `okada` with Okada's (1985) Table 2 and with the uplift of the
`tsdhn` deform step, and read a USGS model of the 2007 Pisco earthquake and a
bodywave inversion. `propagate` matches the `tsdhn` solver's maximum heights
within 1 mm, carries a crest east and north at the shallow-water speed at 40°S,
and lets a wave leave through the edges to within 10% of a domain wide enough
that nothing comes back.
