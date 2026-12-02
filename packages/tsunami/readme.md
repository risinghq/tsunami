# tsunami

`tsunami` turns an earthquake source into the sea-surface uplift that starts a
tsunami. A source is a list of rectangular subfaults. Okada's half-space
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

## Checks

The tests compare `okada` with Okada's (1985) Table 2 and with the uplift of
the `tsdhn` deform step, and read a USGS model of the 2007 Pisco earthquake
and a bodywave inversion.
