"""One-way nesting: an outer run feeds the sides of an inner grid.

The outer run is sampled half a cell outside each side of the inner grid,
from its wet cells only, and the samples are interpolated in time. The inner
run takes them as Nest sides, so its waves leave through the sides while the
outer sea comes in.
"""

from collections.abc import Callable, Sequence

import numpy as np

from tsunami.flood.solver import Flood, Grid, Nest, Sea
from tsunami.source.geo import Array

# The level a side point takes where no outer cell around it is wet: far
# below any bed, so the inner side is dry there.
DRY_LEVEL = -1e4


class Feed:
    """The sea an outer run holds along an inner grid's four sides.

    It records the outer run once when made. Call record after each advance
    of the outer run, then run the inner one no further than that time.
    """

    def __init__(self, outer: Flood, inner: Grid) -> None:
        self._outer = outer
        self._points = [_bilinear(outer.grid, x, y) for x, y in _faces(inner)]
        self._times: list[float] = []
        self._seas: list[list[tuple[Array, Array, Array]]] = [[] for _ in range(4)]
        self.record()

    @property
    def outer(self) -> Flood:
        return self._outer

    def record(self) -> None:
        """Sample the outer run at its current time."""
        if self._times and self._outer.t <= self._times[-1]:
            raise ValueError("the outer run has not moved since the last record")
        level = self._outer.surface
        depth = self._outer.depth
        qx, qy = self._outer.discharge
        for side, (rows, cols, weights) in enumerate(self._points):
            here = level[rows, cols]
            wet = np.isfinite(here)
            w = np.where(wet, weights, 0.0)
            total = w.sum(axis=1)
            some = total > 0.0
            safe = np.where(some, total, 1.0)
            mean = np.where(
                some, (w * np.where(wet, here, 0.0)).sum(axis=1) / safe, 0.0
            )
            h = (w * depth[rows, cols]).sum(axis=1)
            hs = np.where(h > 0.0, h, 1.0)
            u = np.where(h > 0.0, (w * qx[rows, cols]).sum(axis=1) / hs, 0.0)
            v = np.where(h > 0.0, (w * qy[rows, cols]).sum(axis=1) / hs, 0.0)
            self._seas[side].append((np.where(some, mean, DRY_LEVEL), u, v))
        self._times.append(self._outer.t)

    def sides(self) -> list[Nest]:
        """West, east, south and north sides for the inner run."""
        return [Nest(self._sea(side)) for side in range(4)]

    def _sea(self, side: int) -> Sea:
        def sea(t: float) -> tuple[Array, Array, Array]:
            times = self._times
            records = self._seas[side]
            k = int(np.searchsorted(times, t))
            if k == 0:
                return records[0]
            if k == len(times):
                return records[-1]
            a = (t - times[k - 1]) / (times[k] - times[k - 1])
            before, after = records[k - 1], records[k]
            return (
                _blend(before[0], after[0], a),
                before[1] + a * (after[1] - before[1]),
                before[2] + a * (after[2] - before[2]),
            )

        return sea


def cascade(
    runs: Sequence[Flood],
    feeds: Sequence[Feed],
    until: float,
    every: float,
    on_sample: Callable[[float], None] | None = None,
) -> None:
    """Advance a tree of nested runs together, recording each feed.

    runs[0] is the outermost run, and each later run is fed by one feed from
    a run listed before it, so one outer run may feed several inner ones.
    Every step of `every` seconds advances each run in turn, so an inner run
    never steps past what its outer run has recorded.
    on_sample then takes the time they have all reached.
    """
    if len(feeds) != len(runs) - 1:
        raise ValueError("each run but the outermost takes one feed")
    order = {id(run): i for i, run in enumerate(runs)}
    fed: list[list[Feed]] = [[] for _ in runs]
    for feed in feeds:
        at = order.get(id(feed.outer))
        if at is None:
            raise ValueError("a feed's outer run is not in the cascade")
        fed[at].append(feed)
    t = runs[0].t
    while t < until:
        t = min(t + every, until)
        for run, outgoing in zip(runs, fed, strict=True):
            run.run(t)
            for feed in outgoing:
                feed.record()
        if on_sample is not None:
            on_sample(t)


def _faces(inner: Grid) -> list[tuple[Array, Array]]:
    """Points half a cell outside the west, east, south and north sides."""
    x, y = inner.x(), inner.y()
    west, east = x[0] - inner.dx / 2, x[-1] + inner.dx / 2
    south, north = y[0] - inner.dy / 2, y[-1] + inner.dy / 2
    return [
        (np.full_like(y, west), y),
        (np.full_like(y, east), y),
        (x, np.full_like(x, south)),
        (x, np.full_like(x, north)),
    ]


def _bilinear(outer: Grid, x: Array, y: Array) -> tuple[Array, Array, Array]:
    """Rows, columns and weights of the four outer cells around each point."""
    ny, nx = outer.shape
    fx = (x - outer.x0) / outer.dx
    fy = (y - outer.y0) / outer.dy
    if fx.min() < 0 or fx.max() > nx - 1 or fy.min() < 0 or fy.max() > ny - 1:
        raise ValueError("the inner grid's sides reach past the outer grid")
    i = np.minimum(fx.astype(int), nx - 2)
    j = np.minimum(fy.astype(int), ny - 2)
    ax, ay = fx - i, fy - j
    rows = np.stack([j, j, j + 1, j + 1], axis=1)
    cols = np.stack([i, i + 1, i, i + 1], axis=1)
    weights = np.stack(
        [(1 - ax) * (1 - ay), ax * (1 - ay), (1 - ax) * ay, ax * ay], axis=1
    )
    return rows, cols, weights


def _blend(before: Array, after: Array, a: float) -> Array:
    # A point that dries or wets between records takes the nearer record,
    # not a level halfway to DRY_LEVEL.
    dry = (before <= DRY_LEVEL) | (after <= DRY_LEVEL)
    nearer = after if a >= 0.5 else before
    return np.where(dry, nearer, before + a * (after - before))
