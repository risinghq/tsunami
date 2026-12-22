"""An earthquake's flooding of one coast, on grids nested one way.

`inundate` runs our solver from the open sea to a 1 arc-second box of land.
A run that nests its own grids starts each of them with `Quake.on`.
"""

from collections.abc import Callable, Sequence
from dataclasses import dataclass, replace
from pathlib import Path
from typing import Self

import numpy as np

from tsunami.domain import Grid, read_elevation
from tsunami.flood import (
    Checkpoint,
    Feed,
    Flood,
    Side,
    cascade,
    fingerprint,
    open_sea,
)
from tsunami.flood import Grid as Bed
from tsunami.initial import seafloor, surface
from tsunami.inundation.box import Box
from tsunami.inundation.fgmax import DRY, Flooding, Maxima, flooding
from tsunami.inundation.topography import coastal, read_tiles, refine, within
from tsunami.source import Subfault
from tsunami.source.geo import Array

MANNING = 0.025

# Level ratios below ETOPO's 1' cells: 15", 3" and the DEM's 1".
STEP = 1 / 60
RATIOS = (4, 5, 3)

# Degrees of 15" bathymetry around the box, where level 2 may refine.
# Outside it the run stays at 1': a near-field wave is tens of kilometres
# long, and refining the whole domain overflows GeoClaw's 10000 grids.
APPROACH = 1.25

# Degrees around the box where level 3 may refine. At 3" a wider bay
# holds millions of cells, all flagged while the near-field wave passes.
BAY = 0.3

# The fine topography reaches past the box by this share of its size, so
# the finest level never reads coarser topography at its edge.
PAD = 0.1

# Seconds between the samples one level passes to the next.
SAMPLE = 5.0

# float32 rounds a level to half a millimetre over the deepest sea and to a
# micron at the shore. docs/performance.md compares a run in each precision.
PRECISION = np.float32


@dataclass(frozen=True)
class Quake:
    """The sea surface and the seafloor's rise at time zero, as depth fields."""

    sea: Grid
    uplift: Grid

    @classmethod
    def of(cls, coarse: Grid, faults: Sequence[Subfault]) -> Self:
        window, lift = seafloor(coarse, faults)
        return cls(
            sea=Grid(lon=coarse.lon, lat=coarse.lat, depth=surface(coarse, faults)),
            uplift=Grid(lon=window.lon, lat=window.lat, depth=lift),
        )

    def on(self, topography: Grid) -> tuple[Bed, Array]:
        """The lifted bed and the water level at time zero on the topography's cells."""
        lon, lat = topography.lon[None, :], topography.lat[:, None]
        elevation = -topography.depth
        bed = elevation + within(self.uplift, lon, lat)
        grid = Bed(
            bed,
            topography.dlon,
            topography.dlat,
            float(topography.lon[0]),
            float(topography.lat[0]),
            spherical=True,
        )
        return grid, np.where(open_sea(elevation), within(self.sea, lon, lat), bed)


@dataclass(frozen=True)
class Elevation:
    """Where a run reads its sea floor and ground.

    coarse is ETOPO at 60 arc-seconds and approach its tiles at 15. The dem
    tiles are at 1 arc-second. terrain holds bare-earth tiles on the DEM's
    cells, whose ground replaces the DEM's land.
    """

    coarse: Path
    approach: Sequence[Path]
    dem: Sequence[Grid]
    terrain: Sequence[Grid] = ()


@dataclass(frozen=True)
class Ground:
    """The elevation read for one box, coarsest first."""

    coarse: Grid
    approach: Grid
    fine: Grid

    def under(self, sea_level: float) -> Self:
        """The same ground measured from a sea that many metres higher.

        The solver's still water is at zero, so a tide enters a run as deeper
        sea and lower land. Everything the run reports is then relative to it.
        """
        if sea_level == 0:
            return self
        return replace(
            self,
            coarse=_deeper(self.coarse, sea_level),
            approach=_deeper(self.approach, sea_level),
            fine=_deeper(self.fine, sea_level),
        )


def _deeper(grid: Grid, metres: float) -> Grid:
    return replace(grid, depth=grid.depth + metres)


def read_ground(elevation: Elevation, domain: Box, box: Box) -> Ground:
    """Read the elevation a run over the domain needs to flood the box."""
    coarse = read_elevation(elevation.coarse, *domain.bounds)
    approach = read_approach(elevation.approach, box)
    return Ground(
        coarse, approach, shore(elevation.dem, approach, box, elevation.terrain)
    )


def read_approach(tiles: Sequence[Path], box: Box) -> Grid:
    return read_tiles(tiles, *box.grow(APPROACH).bounds)


def shore(
    dem: Sequence[Grid], approach: Grid, box: Box, terrain: Sequence[Grid] = ()
) -> Grid:
    """The finest level's topography: the box and its margin on the DEM's cells."""
    around = box.grow(PAD * (box.east - box.west))
    return coastal(dem, approach, *around.bounds, terrain=terrain)


@dataclass(frozen=True)
class Inundation:
    """The finest level of a finished run.

    bed is the ground after the earthquake, depth the deepest water each cell
    held and level its highest water level, NaN where the cell stayed dry.
    """

    box: Box
    quake: Quake
    topography: Grid
    bed: Array
    depth: Array
    level: Array

    def maxima(self) -> Maxima:
        lat, lon = np.meshgrid(self.topography.lat, self.topography.lon, indexing="ij")
        return Maxima(
            lon=lon.ravel(),
            lat=lat.ravel(),
            bed=self.bed.ravel(),
            depth=self.depth.ravel(),
            arrival=np.full(lon.size, np.nan),
        )

    def on_land(self) -> Grid:
        """The deepest water over the box's land, NaN on dry cells and the sea."""
        lon, lat = self.topography.lon, self.topography.lat
        rise = within(self.quake.uplift, lon[None, :], lat[:, None])
        flooded = (self.bed - rise > 0.0) & (self.depth > DRY)
        cols = (lon >= self.box.west) & (lon <= self.box.east)
        rows = (lat >= self.box.south) & (lat <= self.box.north)
        depth = np.where(flooded, self.depth, np.nan)
        return Grid(lon=lon[cols], lat=lat[rows], depth=depth[np.ix_(rows, cols)])

    def flooding(self) -> Flooding:
        return flooding(self.maxima().within(self.box), self.quake.uplift)


def inundate(
    faults: Sequence[Subfault],
    ground: Ground,
    box: Box,
    duration: float,
    *,
    manning: float = MANNING,
    on_sample: Callable[[float], None] | None = None,
    checkpoint: Checkpoint | None = None,
) -> Inundation:
    """Run the earthquake over the coarse grid and flood the box for duration seconds.

    Each level is a fixed grid over the region GeoClaw lets that level refine,
    and starts from the same sea surface. The outer one has open sides; each
    other is fed by the level around it. on_sample takes the simulated time
    every SAMPLE seconds, and the run stops when it raises. A run that died
    continues from its checkpoint to the same numbers.
    """
    quake = Quake.of(ground.coarse, faults)
    bay = box.grow(BAY).bounds
    levels = [
        ground.coarse,
        ground.approach,
        refine(ground.approach.dlon / RATIOS[1], *bay, ground.approach, ground.fine),
        ground.fine,
    ]
    starts = [quake.on(level) for level in levels]
    key = fingerprint(
        [manning]
        + [
            start
            for grid, sea in starts
            for start in (grid.x0, grid.y0, grid.dx, grid.dy, grid.z, sea)
        ],
        PRECISION,
    )
    saved = checkpoint and checkpoint.load(key, [grid.shape for grid, _ in starts])
    runs: list[Flood] = []
    feeds: list[Feed] = []
    for i, (grid, sea) in enumerate(starts):
        if runs:
            feeds.append(Feed(runs[-1], grid))
        sides: Sequence[Side] = feeds[-1].sides() if feeds else ["open"] * 4
        runs.append(Flood(grid, sea, manning=manning, sides=sides, dtype=PRECISION))
        # Before the next feed, which records this run at the time it has.
        if saved:
            runs[-1].restore(saved[i])

    def sampled(time: float) -> None:
        if on_sample is not None:
            on_sample(time)
        if checkpoint is not None:
            checkpoint.tick(key, runs)

    cascade(runs, feeds, duration, SAMPLE, sampled)
    if checkpoint is not None:
        checkpoint.clear()
    finest = runs[-1]
    return Inundation(
        box, quake, ground.fine, finest.grid.z, finest.max_depth, finest.max_surface
    )
