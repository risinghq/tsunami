"""Cut Slab2's South America depth grid down to the table the regime rule reads.

Slab2 (Hayes et al. 2018, https://doi.org/10.5066/F7PV6JNV) is public domain.
Its file `sam_slab2_dep_02.23.18.grd` holds the depth of the slab top in km,
negative downwards, at 0.05° with longitudes from 0 to 360. The table keeps
every second node over Peru and its margins, as positive km with NaN where
Slab2 has no slab.

    uv run python scripts/slab2_peru.py sam_slab2_dep_02.23.18.grd
"""

import argparse
from pathlib import Path

import h5py
import numpy as np

TABLE = Path("packages/tsunami/tsunami/strongmotion/slab2_peru.npz")
WEST, EAST, SOUTH, NORTH = -86.0, -64.0, -24.0, 4.0
STRIDE = 2


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("grid", type=Path)
    parser.add_argument("--out", type=Path, default=TABLE)
    args = parser.parse_args()
    with h5py.File(args.grid) as grid:
        lon = grid["x"][:] - 360.0
        lat = grid["y"][:]
        depth = grid["z"][:]
    columns = np.flatnonzero((lon >= WEST - 1e-6) & (lon <= EAST + 1e-6))[::STRIDE]
    rows = np.flatnonzero((lat >= SOUTH - 1e-6) & (lat <= NORTH + 1e-6))[::STRIDE]
    np.savez_compressed(
        args.out,
        lon=lon[columns].round(3),
        lat=lat[rows].round(3),
        depth=-depth[np.ix_(rows, columns)].astype(np.float32),
    )


if __name__ == "__main__":
    main()
