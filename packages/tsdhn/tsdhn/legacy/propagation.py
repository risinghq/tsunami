"""Linear shallow-water propagation port of `model/tsunami1.for`."""

import logging
import zipfile
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from typing import cast

import numba
import numpy as np

from tsdhn.constants import (
    STANDARD_GRAVITY_M_PER_S2,
    TSUNAMI_SOLVER_EARTH_RADIUS_M,
)
from tsdhn.legacy.fault_plane import Window
from tsdhn.legacy.fixed_width import rounded_float32
from tsdhn.utils.file_utils import atomic_write

logger = logging.getLogger(__name__)

# Numba has no type stubs for prange, so this alias gives mypy its type.
prange = cast("Callable[[int, int], range]", numba.prange)


def _jit[F: Callable[..., None]](fn: F) -> F:
    # Keep IEEE float32 evaluation order. Parallel writes are independent.
    return cast("F", numba.njit(cache=True, parallel=True)(fn))


IA = 2461
JA = 2056
_DELTA = np.float32(240.0) / np.float32(3600.0)
_DT = np.float32(3.0)
KE = 33602
KD = 20
NG = 17
_RT = np.float32(TSUNAMI_SOLVER_EARTH_RADIUS_M)
_BLATA = np.float32(-76.006)
# Compute pi through float32 atan to match the legacy Fortran arithmetic.
_PI = np.float32(4.0) * np.arctan(np.float32(1.0))
_DA = _PI * _DELTA / np.float32(180.0)
_GG = np.float32(STANDARD_GRAVITY_M_PER_S2)
_FLUSH = np.float32(1.0e-5)


def _read_tidal_dat(path: Path) -> tuple[np.ndarray, np.ndarray]:
    # The solver uses gauge indices. Gauge names are metadata only.
    ip = np.empty(NG, dtype=np.int64)
    jp = np.empty(NG, dtype=np.int64)
    lines = [line for line in path.read_text().splitlines() if line.strip()]
    for gauge, line in enumerate(lines[:NG]):
        _name, i_text, j_text = line.split()[:3]
        ip[gauge] = int(i_text)
        jp[gauge] = int(j_text)
    return ip, jp


def _read_grid_a(path: Path) -> np.ndarray:
    # Preserve the legacy shallow-water floor for positive depths below 10 m.
    grid = np.loadtxt(path, dtype=np.float32)
    if grid.shape != (IA, JA):
        raise ValueError(f"Unexpected grid_a.grd shape: {grid.shape}")
    grid[(grid > 0.0) & (grid < 10.0)] = np.float32(10.0)
    return grid


def _hmn(h: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """Return depths at the staggered discharge nodes.

    HM averages along I (last row keeps H itself), HN along J (last column
    keeps H itself).
    """
    hm = np.empty_like(h)
    hn = np.empty_like(h)
    half = np.float32(0.5)
    hm[:-1, :] = half * (h[:-1, :] + h[1:, :])
    hm[-1, :] = h[-1, :]
    hn[:, :-1] = half * (h[:, :-1] + h[:, 1:])
    hn[:, -1] = h[:, -1]
    return hm, hn


def _prelim(
    hm: np.ndarray, hn: np.ndarray
) -> tuple[np.ndarray, np.ndarray, np.ndarray, np.ndarray]:
    """Build latitude and momentum factors for the solver.

    RZ and RN advance by repeated float32 addition of DA. The scalar walk
    preserves the accumulated rounding of the reference solver.
    """
    ja = hm.shape[1]
    rx = np.empty(ja, dtype=np.float32)
    cj = np.empty(ja, dtype=np.float32)
    rz = _BLATA * _PI / np.float32(180.0)
    rn = rz + _DA / np.float32(2.0)
    for j in range(ja):
        rx[j] = _DT / (_RT * np.cos(rz) * _DA)
        cj[j] = np.cos(rn)
        rz += _DA
        rn += _DA
    xx = (rx * _GG)[np.newaxis, :] * hm
    yy = _DT * _GG * hn / (_RT * _DA)
    return rx, cj, xx, yy


@_jit
def _mass(
    z1: np.ndarray,
    z2: np.ndarray,
    m1: np.ndarray,
    n1: np.ndarray,
    h: np.ndarray,
    rx: np.ndarray,
    cj: np.ndarray,
) -> None:
    """Apply continuity to wet interior cells and flush small elevations."""
    ia, ja = h.shape
    zero = np.float32(0.0)
    for i in prange(1, ia):
        for j in range(1, ja):
            if h[i, j] > zero:
                z = (
                    z1[i, j]
                    - rx[j] * (m1[i, j] - m1[i - 1, j])
                    - rx[j] * (n1[i, j] * cj[j] - n1[i, j - 1] * cj[j - 1])
                )
                if abs(z) < _FLUSH:
                    z = zero
                z2[i, j] = z
            else:
                z2[i, j] = zero


@_jit
def _bout(
    z2: np.ndarray,
    m_prev: np.ndarray,
    n_prev: np.ndarray,
    h: np.ndarray,
) -> None:
    """Apply open-boundary radiation on the four grid edges.

    The edge passes run in a fixed order, so the second pass owns a corner.
    The caller passes the previous step's momentum.
    """
    ia, ja = h.shape
    half = np.float32(0.5)
    zero = np.float32(0.0)
    for pass_index in range(2):
        j = 1 if pass_index == 0 else ja - 1
        for i in prange(1, ia - 1):
            if h[i, j] < zero:
                continue
            cc = np.sqrt(_GG * h[i, j])
            uu = half * abs(m_prev[i, j] + m_prev[i - 1, j])
            n_edge = n_prev[i, j] if pass_index == 0 else n_prev[i, j - 1]
            uu = np.sqrt(uu * uu + n_edge * n_edge)
            zz = uu / cc
            if (pass_index == 0 and n_edge > zero) or (
                pass_index == 1 and n_edge < zero
            ):
                zz = -zz
            z2[i, j] = zz
    for pass_index in range(2):
        i = 1 if pass_index == 0 else ia - 1
        for j in prange(1, ja - 1):
            if h[i, j] < zero:
                continue
            cc = np.sqrt(_GG * h[i, j])
            uu = half * abs(n_prev[i, j] + n_prev[i, j - 1])
            m_edge = m_prev[i, j] if pass_index == 0 else m_prev[i - 1, j]
            uu = np.sqrt(uu * uu + m_edge * m_edge)
            zz = uu / cc
            if (pass_index == 0 and m_edge > zero) or (
                pass_index == 1 and m_edge < zero
            ):
                zz = -zz
            z2[i, j] = zz


@_jit
def _mmnt(
    z2: np.ndarray,
    m1: np.ndarray,
    m2: np.ndarray,
    n1: np.ndarray,
    n2: np.ndarray,
    h: np.ndarray,
    xx: np.ndarray,
    yy: np.ndarray,
) -> None:
    """Update momentum from the new elevation across wet cells."""
    ia, ja = h.shape
    zero = np.float32(0.0)
    for i in prange(1, ia - 1):
        for j in range(1, ja):
            if h[i, j] > zero and h[i + 1, j] > zero:
                m = m1[i, j] - xx[i, j] * (z2[i + 1, j] - z2[i, j])
                if abs(m) < _FLUSH:
                    m = zero
                m2[i, j] = m
            else:
                m2[i, j] = zero
    for i in prange(1, ia):
        for j in range(1, ja - 1):
            if h[i, j] > zero and h[i, j + 1] > zero:
                n = n1[i, j] - yy[i, j] * (z2[i, j + 1] - z2[i, j])
                if abs(n) < _FLUSH:
                    n = zero
                n2[i, j] = n
            else:
                n2[i, j] = zero


@dataclass(frozen=True)
class Propagation:
    """What the propagation leaves for the reports."""

    # Maximum height per cell over the sampled steps, float32, (IA, JA).
    zmax: np.ndarray
    # The sampling time of each gauge row, in whole minutes.
    minutes: np.ndarray
    # Sea level at each gauge, float64, (len(minutes), NG).
    gauges: np.ndarray
    # Seconds until the sea first moved ARRIVAL_METRES at a gauge sample,
    # float32, (IA, JA); NaN where it never did.
    arrival: np.ndarray
    # The sea surface every FRAME_EVERY gauge samples on every FRAME_STRIDE-th
    # cell, float32, (frames, IA / FRAME_STRIDE, JA / FRAME_STRIDE).
    frames: np.ndarray
    # The second of each frame.
    frame_seconds: np.ndarray
    # Cells with sea, (IA, JA).
    wet: np.ndarray


# The arrival map marks the wave front where the sea first moves this far,
# as the forecast's FRONT does.
ARRIVAL_METRES = np.float32(0.001)
# The timelapse keeps the forecast's budget: KE steps make 1681 gauge
# samples, so 113 frames 15 minutes apart of 411 x 343 = 141 000 cells.
FRAME_EVERY = 15
FRAME_STRIDE = 6


# Bump when the solver changes, so an old checkpoint is not resumed.
_SOLVER_VERSION = 2
_CHECKPOINT_INTERVAL = 2000


def _frame_shape() -> tuple[int, int]:
    return -(-IA // FRAME_STRIDE), -(-JA // FRAME_STRIDE)


@dataclass
class _State:
    """Every time level needed to resume after a worker restart."""

    k: int  # the last completed step
    z1: np.ndarray
    z2: np.ndarray
    m1: np.ndarray
    m2: np.ndarray
    n1: np.ndarray
    n2: np.ndarray
    zmax: np.ndarray
    gauges: list[np.ndarray]
    arrival: np.ndarray
    frames: list[np.ndarray]

    @classmethod
    def initial(cls, window: Window, uplift: np.ndarray) -> _State:
        def zeros() -> np.ndarray:
            return np.zeros((IA, JA), dtype=np.float32)

        # The first Fortran row and column remain outside the interior update.
        z1 = zeros()
        z1[window.slices] = uplift
        arrival = np.full((IA, JA), np.nan, dtype=np.float32)
        return cls(
            0, z1, zeros(), zeros(), zeros(), zeros(), zeros(), zeros(), [], arrival, []
        )

    def sample(self, kk: int, gauge_i: np.ndarray, gauge_j: np.ndarray) -> None:
        """Record the gauges, maxima, arrivals and frame of step index kk."""
        z = self.z2
        if len(self.gauges) % FRAME_EVERY == 0:
            self.frames.append(z[::FRAME_STRIDE, ::FRAME_STRIDE].copy())
        self.gauges.append(z[gauge_i, gauge_j].copy())
        np.maximum(self.zmax, z, out=self.zmax)
        reached = np.isnan(self.arrival) & (np.abs(z) >= ARRIVAL_METRES)
        self.arrival[reached] = np.float32(kk) * _DT

    def save(self, path: Path) -> None:
        gauges = np.stack(self.gauges) if self.gauges else np.empty((0, NG), np.float32)
        frames = (
            np.stack(self.frames)
            if self.frames
            else np.empty((0, *_frame_shape()), np.float32)
        )
        with atomic_write(path) as tmp_path, tmp_path.open("wb") as handle:
            np.savez(
                handle,
                version=np.int64(_SOLVER_VERSION),
                k=np.int64(self.k),
                z1=self.z1,
                z2=self.z2,
                m1=self.m1,
                m2=self.m2,
                n1=self.n1,
                n2=self.n2,
                zmax=self.zmax,
                gauges=gauges,
                arrival=self.arrival,
                frames=frames,
            )

    @classmethod
    def load(cls, path: Path) -> _State | None:
        if not path.is_file():
            return None
        try:
            with np.load(path) as data:
                if int(data["version"]) != _SOLVER_VERSION:
                    raise ValueError("checkpoint predates a solver change")
                state = cls(
                    k=int(data["k"]),
                    z1=data["z1"],
                    z2=data["z2"],
                    m1=data["m1"],
                    m2=data["m2"],
                    n1=data["n1"],
                    n2=data["n2"],
                    zmax=data["zmax"],
                    gauges=list(data["gauges"]),
                    arrival=data["arrival"],
                    frames=list(data["frames"]),
                )
                gauge_shape = data["gauges"].shape
                frame_shape = data["frames"].shape
            fields = (state.z1, state.z2, state.m1, state.m2, state.n1, state.n2)
            for array in (*fields, state.zmax, state.arrival):
                if array.shape != (IA, JA) or array.dtype != np.float32:
                    raise ValueError("checkpoint array shape or dtype mismatch")
            if not 0 <= state.k <= KE:
                raise ValueError("checkpoint step index out of range")
            samples = _samples_through(state.k)
            if gauge_shape != (samples, NG):
                raise ValueError("checkpoint gauge rows do not match its step")
            if frame_shape != (-(-samples // FRAME_EVERY), *_frame_shape()):
                raise ValueError("checkpoint frames do not match its step")
        except OSError, EOFError, KeyError, ValueError, zipfile.BadZipFile:
            logger.warning("tsunami checkpoint %s is unusable, starting over", path)
            return None
        return state


def _samples_through(k: int) -> int:
    """How many gauge rows steps 1..k record."""
    return 0 if k == 0 else (k - 1) // KD + 1


def propagate(
    window: Window, uplift: np.ndarray, model_dir: Path, checkpoint: Path
) -> Propagation:
    """Propagate `uplift`, placed at `window`, for KE steps of _DT seconds.

    The state is saved to `checkpoint` every _CHECKPOINT_INTERVAL steps, and a
    run that finds one there resumes from it. A finished run deletes it.
    """
    ip, jp = _read_tidal_dat(model_dir / "tidal.dat")
    h = _read_grid_a(model_dir / "bathy" / "grid_a.grd")
    hm, hn = _hmn(h)
    rx, cj, xx, yy = _prelim(hm, hn)

    s = _State.load(checkpoint)
    if s is None:
        s = _State.initial(window, uplift)
    else:
        logger.info("resuming tsunami run from step %d of %d", s.k, KE)

    gauge_i = ip - 1
    gauge_j = jp - 1
    for k in range(s.k + 1, KE + 1):
        kk = k - 1
        if k % 1000 == 0:
            logger.info("tsunami step %d of %d", k, KE)

        _mass(s.z1, s.z2, s.m1, s.n1, h, rx, cj)
        _bout(s.z2, s.m1, s.n1, h)
        _mmnt(s.z2, s.m1, s.m2, s.n1, s.n2, h, xx, yy)

        # The maximum grid is sampled with the gauges, not at every step.
        if kk % KD == 0:
            s.sample(kk, gauge_i, gauge_j)

        # Boundary radiation has already read the previous momentum buffers.
        s.z1, s.z2 = s.z2, s.z1
        s.m1, s.m2 = s.m2, s.m1
        s.n1, s.n2 = s.n2, s.n1
        s.k = k

        if k % _CHECKPOINT_INTERVAL == 0:
            s.save(checkpoint)

    checkpoint.unlink(missing_ok=True)
    samples = np.arange(len(s.gauges), dtype=np.float64)
    seconds = samples * KD * float(_DT)
    return Propagation(
        zmax=rounded_float32(s.zmax, 3).astype(np.float32),
        minutes=seconds / 60.0,
        gauges=rounded_float32(np.stack(s.gauges), 3),
        arrival=s.arrival,
        frames=np.stack(s.frames),
        frame_seconds=seconds[::FRAME_EVERY],
        wet=h > 0.0,
    )
