"""Nonlinear shallow water with wetting and drying, for inundation and run-up.

The leapfrog in tsunami.propagation carries a wave across the ocean, where
the sea is deep and the wave small next to it. On land the depth goes to
zero, the wave is as large as the depth, and the front is a moving shoreline.
This solver is built for that. It is a cell-centred finite volume scheme:

- the hydrostatic reconstruction of Chen and Noelle (2017), which keeps
  still water still on any bed and every depth positive, with Audusse et al.
  (2004) as the alternative;
- HLL fluxes with Toro's dry-bed wave speeds;
- second order in space from minmod slopes of depth, level and velocity,
  and in time from the SSP Runge-Kutta of order two;
- Manning friction as an implicit split step;
- velocity desingularised near dry cells as Kurganov and Petrova (2007) do.

docs/flood.md gives the equations, the papers and the benchmarks it passes.
"""

from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass, replace
from typing import Any, Literal, Self, cast

import numba
import numpy as np
import numpy.typing as npt
from scipy import ndimage

from tsunami.flood import kernel
from tsunami.source.geo import EARTH_RADIUS, Array

type Level = Callable[[float], float | Array]
"""The water level held along a side at time t: one value, or one per cell."""
type Sea = Callable[[float], tuple[float | Array, float | Array, float | Array]]
"""Level, east velocity and north velocity outside a side at time t."""


@dataclass(frozen=True)
class Nest:
    """A side fed by an outer grid: the sea there at each time.

    The side radiates into that sea, so a wave from outside comes in and a
    wave from inside leaves without coming back. A Level side holds the level
    instead and reflects the outgoing wave, which rings in a nested box.
    """

    sea: Sea


type Side = Literal["wall", "open"] | Level | Nest
type Scheme = Literal["chen-noelle", "audusse"]
type _Fields = tuple[Array, Array, Array]
"""Depth, east discharge and north discharge."""

G = 9.81
_PAD = kernel.GHOST
# More than one band of rows per thread lets a thread that finds dry land take
# another while the rest are still at sea.
_BANDS = 4


@dataclass(frozen=True)
class Grid:
    """Bed elevation at cell centres, positive up, row 0 at the south.

    On a Cartesian grid dx, dy, x0 and y0 are metres. On a spherical one they
    are degrees of longitude and latitude, and x0, y0 is the centre of cell
    [0, 0].
    """

    z: Array
    dx: float
    dy: float
    x0: float = 0.0
    y0: float = 0.0
    spherical: bool = False

    @property
    def shape(self) -> tuple[int, int]:
        ny, nx = self.z.shape
        return ny, nx

    def x(self) -> Array:
        return self.x0 + self.dx * np.arange(self.shape[1], dtype=np.float64)

    def y(self) -> Array:
        return self.y0 + self.dy * np.arange(self.shape[0], dtype=np.float64)


def open_sea(elevation: Array) -> npt.NDArray[np.bool_]:
    """The cells below sea level joined to an edge of the grid by sea.

    A hollow inland below sea level is not sea. Filled at time zero, its
    water would sit still and read as sea the wave never reached.
    """
    labels, _ = ndimage.label(elevation < 0.0)
    edges = np.concatenate([labels[0], labels[-1], labels[:, 0], labels[:, -1]])
    return np.isin(labels, edges[edges > 0])


@dataclass(frozen=True)
class _Metrics:
    """Per padded row: x-face length, y-face lengths, area, cell width."""

    side: Array
    south: Array
    north: Array
    area: Array
    width: Array
    height: float

    def cast(self, dtype: type[np.floating]) -> Self:
        """The same lengths in the precision of the fields."""
        lengths: dict[str, Any] = {k: dtype(v) for k, v in vars(self).items()}
        return replace(self, **lengths)


def _metrics(grid: Grid) -> _Metrics:
    rows = grid.shape[0] + 2 * _PAD
    if not grid.spherical:
        ones = np.ones(rows)
        return _Metrics(
            side=grid.dy * ones,
            south=grid.dx * ones,
            north=grid.dx * ones,
            area=grid.dx * grid.dy * ones,
            width=grid.dx * ones,
            height=grid.dy,
        )
    lam = np.radians(grid.dx)
    phi = np.radians(grid.dy)
    lat = np.radians(grid.y0 + grid.dy * (np.arange(rows) - _PAD))
    south = EARTH_RADIUS * np.cos(lat - phi / 2) * lam
    north = EARTH_RADIUS * np.cos(lat + phi / 2) * lam
    area = EARTH_RADIUS**2 * lam * (np.sin(lat + phi / 2) - np.sin(lat - phi / 2))
    return _Metrics(
        side=EARTH_RADIUS * phi * np.ones(rows),
        south=south,
        north=north,
        area=area,
        width=EARTH_RADIUS * np.cos(lat) * lam,
        height=EARTH_RADIUS * phi,
    )


def _sides(sides: Side | Sequence[Side]) -> list[Side]:
    kinds = (
        list(sides)
        if isinstance(sides, Sequence) and not isinstance(sides, str)
        else [sides] * 4
    )
    if len(kinds) != 4:
        raise ValueError("sides are west, east, south and north")
    return kinds


def _codes(kinds: list[Side]) -> np.ndarray:
    def code(kind: Side) -> int:
        if isinstance(kind, Nest) or kind == "open":
            return kernel.OPEN
        return kernel.LEVEL if callable(kind) else kernel.WALL

    return np.array([code(k) for k in kinds], dtype=np.int64)


def _edge(level: Array, side: int) -> Array:
    """The cells of a field along the west, east, south or north side."""
    return (level[:, 0], level[:, -1], level[0, :], level[-1, :])[side]


def _pad_bed(z: Array, sides: np.ndarray) -> Array:
    """The bed in the ghost cells: mirrored at a wall, flat past an open side."""
    out = np.pad(z, _PAD, mode="edge")
    n = _PAD
    if sides[0] == kernel.WALL:
        out[:, :n] = out[:, 2 * n - 1 : n - 1 : -1]
    if sides[1] == kernel.WALL:
        out[:, -n:] = out[:, -n - 1 : -2 * n - 1 : -1]
    if sides[2] == kernel.WALL:
        out[:n, :] = out[2 * n - 1 : n - 1 : -1, :]
    if sides[3] == kernel.WALL:
        out[-n:, :] = out[-n - 1 : -2 * n - 1 : -1, :]
    return np.ascontiguousarray(out)


@dataclass(frozen=True)
class State:
    """What a run changes as it steps, ghost cells included.

    A run made from the same start and given this state steps on to the same
    numbers as the run it came from.
    """

    t: float
    steps: int
    h: Array
    w: Array
    qx: Array
    qy: Array
    hmax: Array
    wmax: Array

    def fields(self) -> dict[str, Array]:
        return {name: np.asarray(value) for name, value in vars(self).items()}

    @classmethod
    def load(
        cls, data: Mapping[str, Array], prefix: str, shape: tuple[int, int]
    ) -> Self:
        """Read back the fields of a run on a grid of this shape."""
        padded = tuple(n + 2 * _PAD for n in shape)

        def field(name: str) -> Array:
            value = data[prefix + name]
            if value.shape != padded:
                raise ValueError(f"{prefix}{name} does not fit the grid")
            return value

        return cls(
            t=float(data[prefix + "t"]),
            steps=int(data[prefix + "steps"]),
            h=field("h"),
            w=field("w"),
            qx=field("qx"),
            qy=field("qy"),
            hmax=field("hmax"),
            wmax=field("wmax"),
        )


class Flood:
    """The state of one flood run and the step that moves it.

    surface is the water level, a field or one still level; the depth is the
    part of it above the bed. u and v are the initial velocities. manning is
    the roughness n in s/m^(1/3), one value or a field. sides are west, east,
    south and north; a side given as a Level holds the sea there at that
    level, the way a wave maker feeds a flume. A Nest side takes the sea of an
    outer grid, the way an ocean model feeds a coastal grid. An open side
    lets a wave out into a still sea at the level each edge cell started at.
    eps bounds the velocity of a film thinner than it, and a
    cell under dry metres holds no discharge. A cell counts as wet for the
    maxima when deeper than wet metres. dtype is the precision of the fields.
    """

    def __init__(
        self,
        grid: Grid,
        surface: float | Array,
        *,
        u: float | Array = 0.0,
        v: float | Array = 0.0,
        manning: float | Array = 0.0,
        sides: Side | Sequence[Side] = "open",
        scheme: Scheme = "chen-noelle",
        g: float = G,
        cfl: float = 0.45,
        eps: float = 1e-3,
        dry: float = 1e-6,
        wet: float = 1e-3,
        dtype: type[np.floating] = np.float64,
    ) -> None:
        self.grid = grid
        kinds = _sides(sides)
        self._sides = _codes(kinds)
        self._levels = [
            (s, k) for s, k in enumerate(kinds) if callable(k) or isinstance(k, Nest)
        ]
        self._metrics = _metrics(grid).cast(dtype)
        self._cn = scheme == "chen-noelle"
        self._kind = cast(Callable[[float], float], dtype)
        self._g = self._kind(g)
        self._cfl = cfl
        self._eps = self._kind(eps)
        self._dry = self._kind(dry)
        self._wet = self._kind(wet)
        ny, nx = grid.shape
        shape = (ny + 2 * _PAD, nx + 2 * _PAD)
        inner = (slice(_PAD, -_PAD), slice(_PAD, -_PAD))
        self._inner = inner
        self._z = _pad_bed(np.asarray(grid.z, dtype=dtype), self._sides)
        depth = np.maximum(np.broadcast_to(surface, grid.shape) - grid.z, 0.0)
        depth = np.where(depth > dry, depth, 0.0)
        self._h = np.zeros(shape, dtype)
        self._h[inner] = depth
        self._qx = np.zeros(shape, dtype)
        self._qx[inner] = depth * np.broadcast_to(u, grid.shape)
        self._qy = np.zeros(shape, dtype)
        self._qy[inner] = depth * np.broadcast_to(v, grid.shape)
        self._n = np.zeros(shape, dtype)
        self._n[inner] = np.broadcast_to(manning, grid.shape)
        self._w = np.zeros(shape, dtype)
        self._u = np.zeros(shape, dtype)
        self._v = np.zeros(shape, dtype)
        self._state = (self._h, self._qx, self._qy)
        self._stage = (
            np.zeros(shape, dtype),
            np.zeros(shape, dtype),
            np.zeros(shape, dtype),
        )
        self._edges = np.zeros((4, max(shape)), dtype)
        self._flows = np.zeros((4, max(shape)), dtype)
        start = depth + grid.z
        for side, kind in enumerate(kinds):
            if kind == "open":
                along = _edge(start, side)
                self._edges[side, : along.size + 2 * _PAD] = np.pad(
                    along, _PAD, mode="edge"
                )
        self.t = 0.0
        self.steps = 0
        self._prepare(self._state, 0.0)
        self._hmax = self._h.copy()
        self._wmax = np.where(self._h > wet, self._w, -np.inf)

    def _hold(self, t: float) -> None:
        """Write the outer level and normal velocity of each fed side at time t."""
        ny, nx = self.grid.shape
        for side, kind in self._levels:
            n = ny if side < 2 else nx
            if isinstance(kind, Nest):
                level, u, v = kind.sea(t)
                flow = np.broadcast_to(np.asarray(u if side < 2 else v), (n,))
                self._flows[side, : n + 2 * _PAD] = np.pad(flow, _PAD, mode="edge")
            else:
                level = kind(t)
            along = np.broadcast_to(np.asarray(level, dtype=np.float64), (n,))
            self._edges[side, : n + 2 * _PAD] = np.pad(along, _PAD, mode="edge")

    def _prepare(self, state: _Fields, t: float) -> None:
        """Levels, ghost cells and velocities of a state at time t."""
        h, qx, qy = state
        self._hold(t)
        kernel.levels(h, self._z, self._w)
        kernel.boundaries(
            h,
            self._w,
            qx,
            qy,
            self._z,
            self._sides,
            self._edges,
            self._flows,
            self._g,
        )
        kernel.velocities(h, qx, qy, self._eps, self._u, self._v)

    def _advance(self, start: _Fields, end: _Fields, dt: float, keep: float) -> None:
        """One stage from a prepared state into end, keeping part of end."""
        m = self._metrics
        kernel.advance(
            *start,
            self._w,
            self._u,
            self._v,
            m.side,
            m.south,
            m.north,
            m.area,
            self._g,
            self._cn,
            self._kind(dt),
            self._kind(keep),
            self._dry,
            min(self.grid.shape[0], _BANDS * numba.get_num_threads()),
            *end,
        )
        self._prepare(end, self.t + dt)

    def stable_step(self) -> float:
        """The largest time step the CFL condition allows now."""
        m = self._metrics
        top = float(
            kernel.speed_limit(self._h, self._u, self._v, m.width, m.height, self._g)
        )
        return self._cfl / top if top > 0.0 else np.inf

    def step(self, limit: float = np.inf) -> float:
        """Advance one step of at most limit seconds; return its length."""
        dt = min(self.stable_step(), limit)
        if not np.isfinite(dt):
            raise ValueError("no water on the grid and no step limit")
        self._advance(self._state, self._stage, dt, 0.0)
        self._advance(self._stage, self._state, dt, 0.5)
        kernel.friction(
            self._h,
            self._qx,
            self._qy,
            self._u,
            self._v,
            self._n,
            self._kind(dt),
            self._g,
            self._eps,
            self._dry,
        )
        kernel.track(self._h, self._w, self._wet, self._hmax, self._wmax)
        self.t += dt
        self.steps += 1
        return dt

    def run(self, until: float) -> None:
        """Step until time until, landing on it exactly."""
        while self.t < until:
            self.step(until - self.t)
        self.t = max(self.t, until)

    def state(self) -> State:
        """The run as it stands. Its arrays change with the next step."""
        return State(
            self.t,
            self.steps,
            self._h,
            self._w,
            self._qx,
            self._qy,
            self._hmax,
            self._wmax,
        )

    def restore(self, state: State) -> None:
        """Continue from the state of a run that had the same start."""
        self.t, self.steps = state.t, state.steps
        self._h[:] = state.h
        self._w[:] = state.w
        self._qx[:] = state.qx
        self._qy[:] = state.qy
        self._hmax[:] = state.hmax
        self._wmax[:] = state.wmax
        kernel.velocities(self._h, self._qx, self._qy, self._eps, self._u, self._v)

    @property
    def depth(self) -> Array:
        return self._h[self._inner].copy()

    @property
    def discharge(self) -> tuple[Array, Array]:
        return self._qx[self._inner].copy(), self._qy[self._inner].copy()

    @property
    def surface(self) -> Array:
        """Water level, NaN where the cell is dry."""
        h = self._h[self._inner]
        return np.where(h > self._wet, self._w[self._inner], np.nan)

    @property
    def level(self) -> Array:
        """Water level where wet and bed elevation where dry."""
        return self._w[self._inner].copy()

    @property
    def max_depth(self) -> Array:
        return self._hmax[self._inner].copy()

    @property
    def max_surface(self) -> Array:
        """Highest level each cell held while wet, NaN where it never was."""
        top = self._wmax[self._inner]
        return np.where(np.isfinite(top), top, np.nan)

    def volume(self) -> float:
        """Water volume in cubic metres, or grid units on a Cartesian grid."""
        area = _metrics(self.grid).area[_PAD:-_PAD, None]
        return float((self._h[self._inner] * area).sum())
