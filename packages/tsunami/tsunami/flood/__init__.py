"""Nonlinear shallow water with wetting and drying, for inundation and run-up.

docs/flood.md gives the equations, the papers and the benchmarks it passes.
"""

from tsunami.flood.nest import Feed, cascade
from tsunami.flood.solver import (
    Flood,
    G,
    Grid,
    Level,
    Nest,
    Scheme,
    Sea,
    Side,
    open_sea,
)

__all__ = [
    "Feed",
    "Flood",
    "G",
    "Grid",
    "Level",
    "Nest",
    "Scheme",
    "Sea",
    "Side",
    "cascade",
    "open_sea",
]
