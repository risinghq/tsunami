"""One stage of the flood scheme, compiled by numba and parallel over rows.

Arrays carry two ghost cells on every side. Index [j, i] of a face array is
the face west of cell i (x faces) or south of row j (y faces), counted over
the padded cells. Each face stores four fluxes: mass, the normal momentum
seen by the cell before it, the same seen by the cell after it, and the
tangential momentum. The two normal values differ by the hydrostatic
reconstruction's interface source, which is what keeps the lake at rest.

A normal momentum flux is stored without the pressure g h^2 / 2 of the cell's
own side of the face. That pressure cancels against the bed slope source, all
but -g h times the change of level across the cell. Leaving both out is exact,
and it spares float32 the difference of two large numbers.

The loops over cells are written to compile to SIMD code. numba reads a float
literal as float64 and widens float32 cells to it, so constants take the
fields' dtype first and the caller passes g and the other scalars in it. Cases
are chosen by value and not by branch, and error_model="numpy" drops the check
for a zero divisor.
"""

import numba
import numpy as np

from tsunami.source.geo import Array

prange = numba.prange

GHOST = 2

WALL = 0
LEVEL = 1
OPEN = 2


@numba.njit(cache=True, inline="always", error_model="numpy")
def _slope(a: float, b: float, half: float, zero: float) -> float:
    """Half the minmod of a and b."""
    return half * (max(min(a, b), zero) + min(max(a, b), zero))


@numba.njit(cache=True, inline="always", error_model="numpy")
def _hll(
    hl: float, ul: float, hr: float, ur: float, g: float, half: float, zero: float
) -> tuple[float, float, float]:
    """Mass and normal momentum flux between two states (Toro 2001, 10.3).

    The momentum comes twice, less the pressure of the left state and less
    that of the right one. Clipping the wave speeds at zero turns the average
    into the upwind flux when both waves run the same way. Two dry sides carry
    no flux.
    """
    one = half + half
    two = one + one
    cl = np.sqrt(g * hl)
    cr = np.sqrt(g * hr)
    cs = max(half * (cl + cr) + half * half * (ul - ur), zero)
    us = half * (ul + ur) + cl - cr
    sl = min(ul - cl, us - cs)
    sr = max(ur + cr, us + cs)
    sl = ul - cl if hr <= zero else sl
    sr = ul + two * cl if hr <= zero else sr
    sl = ur - two * cr if hl <= zero else sl
    sr = ur + cr if hl <= zero else sr
    sl = min(sl, zero)
    sr = max(sr, zero)
    ql = hl * ul
    qr = hr * ur
    jump = half * g * (hr - hl) * (hr + hl)
    fl = ql * ul
    fr = qr * ur + jump
    span = sr - sl
    span = span if span > zero else one
    mass = (sr * ql - sl * qr + sl * sr * (hr - hl)) / span
    momentum = (sr * fl - sl * fr + sl * sr * (qr - ql)) / span
    return mass, momentum, momentum - jump


@numba.njit(cache=True, inline="always", error_model="numpy")
def _face(
    hl: float,
    wl: float,
    ul: float,
    vl: float,
    hr: float,
    wr: float,
    ur: float,
    vr: float,
    g: float,
    chen_noelle: bool,
    half: float,
    zero: float,
) -> tuple[float, float, float, float]:
    """Fluxes through one face from its two reconstructed sides.

    Chen and Noelle (2017) lower the interface bed to the lower water level
    when only one side is wet, so water on a slope above a dry cell is pushed
    downhill. Audusse et al. (2004) take the higher bed and hold it back.
    """
    zl = wl - hl
    zr = wr - hr
    if chen_noelle:
        zf = min(max(zl, zr), wl, wr)
        hm = max(zero, min(wl - zf, hl))
        hp = max(zero, min(wr - zf, hr))
    else:
        zf = max(zl, zr)
        hm = max(zero, wl - zf)
        hp = max(zero, wr - zf)
    mass, left, right = _hll(hm, ul, hp, ur, g, half, zero)
    if chen_noelle:
        left += half * g * (hl + hm) * ((hm - hl) + (zf - zl))
        right += half * g * (hr + hp) * ((hp - hr) + (zf - zr))
    tangent = mass * (vl if mass > zero else vr)
    return mass, left, right, tangent


type _Around = tuple[Array, Array, Array, Array]
"""One field in the two cells before each face of a row and the two after it."""


@numba.njit(cache=True, inline="always", error_model="numpy")
def _sides(q: _Around, i: int, half: float, zero: float) -> tuple[float, float]:
    """A field on both sides of face i, reconstructed from its slopes."""
    before = q[1][i] - q[0][i]
    across = q[2][i] - q[1][i]
    after = q[3][i] - q[2][i]
    return (
        q[1][i] + _slope(before, across, half, zero),
        q[2][i] - _slope(across, after, half, zero),
    )


@numba.njit(cache=True, inline="always", error_model="numpy")
def _faces(
    h: _Around, w: _Around, u: _Around, v: _Around, g: float, cn: bool, out: Array
) -> None:
    """Fluxes through a row of faces, into out[4, faces].

    u is the velocity normal to the faces and v the one along them.
    """
    kind = h[0].dtype.type
    half, zero = kind(0.5), kind(0.0)
    mass, left, right, tangent = out[0], out[1], out[2], out[3]
    for i in range(mass.size):
        hl, hr = _sides(h, i, half, zero)
        wl, wr = _sides(w, i, half, zero)
        ul, ur = _sides(u, i, half, zero)
        vl, vr = _sides(v, i, half, zero)
        mass[i], left[i], right[i], tangent[i] = _face(
            hl, wl, ul, vl, hr, wr, ur, vr, g, cn, half, zero
        )


@numba.njit(cache=True, inline="always", error_model="numpy")
def _per_depth(d: float, e4: float, root: float, zero: float, one: float) -> float:
    """1/d, bounded as d goes to zero (Kurganov 2007). root is sqrt(2)."""
    d4 = d * d * d * d
    scale: float = root * d / np.sqrt(d4 + max(d4, e4) if d > zero else one)
    return scale


@numba.njit(cache=True, parallel=True, error_model="numpy")
def velocities(h: Array, qx: Array, qy: Array, eps: float, u: Array, v: Array) -> None:
    """Velocity from discharge over the whole padded grid."""
    ny, nx = h.shape
    kind = h.dtype.type
    zero, one, root = kind(0.0), kind(1.0), kind(np.sqrt(2.0))
    e4 = eps * eps * eps * eps
    for j in prange(ny):
        for i in range(nx):
            scale = _per_depth(h[j, i], e4, root, zero, one)
            u[j, i] = qx[j, i] * scale
            v[j, i] = qy[j, i] * scale


@numba.njit(cache=True, inline="always")
def _inflow(
    h: float, q: float, level: float, bed: float, g: float, out: float
) -> tuple[float, float]:
    """Depth and normal discharge of a ghost cell held at a given level.

    The characteristic leaving the domain carries u - 2c out through a west or
    south side and u + 2c through an east or north one; out is -1 or +1 to
    match. Keeping it fixes the ghost velocity, so a wave reflected inside
    leaves through the side instead of bouncing off it.
    """
    depth = max(level - bed, 0.0)
    if depth == 0.0:
        return 0.0, 0.0
    u = q / h if h > 0.0 else 0.0
    return depth, depth * (u - out * 2.0 * (np.sqrt(g * depth) - np.sqrt(g * h)))


@numba.njit(cache=True, inline="always")
def _radiate(
    h: float, q: float, level: float, flow: float, bed: float, g: float, out: float
) -> tuple[float, float]:
    """Depth and normal discharge of a ghost cell on an open side.

    The ghost takes the outgoing invariant from inside and the incoming one
    from the sea outside, at the given level and normal velocity flow. A wave
    from inside crosses the side and nothing comes back in; a wave in the
    outside state enters. Holding the level instead would reflect the first
    upside down.
    """
    u = q / h if h > 0.0 else 0.0
    c, outer = np.sqrt(g * h), np.sqrt(g * max(level - bed, 0.0))
    if outer == 0.0:
        flow = 0.0
    celerity = (out * (u - flow) + 2.0 * c + 2.0 * outer) / 4.0
    if celerity <= 0.0:
        return 0.0, 0.0
    depth = celerity * celerity / g
    return depth, depth * (u + flow + out * 2.0 * (c - outer)) / 2.0


@numba.njit(cache=True, inline="always")
def _ghost(
    kind: int,
    h: float,
    q: float,
    level: float,
    flow: float,
    bed: float,
    g: float,
    out: float,
) -> tuple[float, float]:
    if kind == OPEN:
        return _radiate(h, q, level, flow, bed, g, out)
    return _inflow(h, q, level, bed, g, out)


@numba.njit(cache=True)
def boundaries(
    h: Array,
    w: Array,
    qx: Array,
    qy: Array,
    z: Array,
    sides: Array,
    edges: Array,
    flows: Array,
    g: float,
) -> None:
    """Fill the ghost cells: a wall mirrors, a LEVEL side holds a level.

    sides holds the kind of the west, east, south and north side in order.
    A LEVEL side holds its ghosts at edges[side], one level per padded row or
    column; an OPEN side radiates into an outer sea at level edges[side] and
    normal velocity flows[side]. The bed in the ghosts was set once at start
    and stays.
    """
    ny, nx = h.shape
    for k in range(GHOST):
        for side in range(4):
            wall = sides[side] == WALL
            out = -1.0 if side % 2 == 0 else 1.0
            if side < 2:
                if side == 0:
                    ghost = GHOST - 1 - k
                    src = GHOST + k if wall else GHOST
                else:
                    ghost = nx - GHOST + k
                    src = nx - GHOST - 1 - k if wall else nx - GHOST - 1
                for j in range(ny):
                    if wall:
                        h[j, ghost] = h[j, src]
                        qx[j, ghost] = -qx[j, src]
                        qy[j, ghost] = qy[j, src]
                    else:
                        d, q = _ghost(
                            sides[side],
                            h[j, src],
                            qx[j, src],
                            edges[side, j],
                            flows[side, j],
                            z[j, ghost],
                            g,
                            out,
                        )
                        h[j, ghost] = d
                        qx[j, ghost] = q
                        qy[j, ghost] = (
                            qy[j, src] * d / h[j, src] if h[j, src] > 0.0 else 0.0
                        )
                    w[j, ghost] = h[j, ghost] + z[j, ghost]
            else:
                if side == 2:
                    ghost = GHOST - 1 - k
                    src = GHOST + k if wall else GHOST
                else:
                    ghost = ny - GHOST + k
                    src = ny - GHOST - 1 - k if wall else ny - GHOST - 1
                for i in range(nx):
                    if wall:
                        h[ghost, i] = h[src, i]
                        qx[ghost, i] = qx[src, i]
                        qy[ghost, i] = -qy[src, i]
                    else:
                        d, q = _ghost(
                            sides[side],
                            h[src, i],
                            qy[src, i],
                            edges[side, i],
                            flows[side, i],
                            z[ghost, i],
                            g,
                            out,
                        )
                        h[ghost, i] = d
                        qy[ghost, i] = q
                        qx[ghost, i] = (
                            qx[src, i] * d / h[src, i] if h[src, i] > 0.0 else 0.0
                        )
                    w[ghost, i] = h[ghost, i] + z[ghost, i]


@numba.njit(cache=True, inline="always")
def _along(q: Array, j: int) -> _Around:
    """The cells around each interior x face of row j."""
    row = q[j]
    n = row.size - 2 * GHOST + 1
    return row[:n], row[1 : n + 1], row[2 : n + 2], row[3 : n + 3]


@numba.njit(cache=True, inline="always")
def _across(q: Array, j: int) -> _Around:
    """The cells around each interior y face south of row j."""
    inner = q[:, GHOST:-GHOST]
    return inner[j - 2], inner[j - 1], inner[j], inner[j + 1]


@numba.njit(cache=True, parallel=True, error_model="numpy")
def advance(
    h: Array,
    qx: Array,
    qy: Array,
    w: Array,
    u: Array,
    v: Array,
    side: Array,
    south: Array,
    north: Array,
    area: Array,
    g: float,
    cn: bool,
    dt: float,
    keep: float,
    dry: float,
    bands: int,
    ho: Array,
    qxo: Array,
    qyo: Array,
) -> None:
    """One Runge-Kutta stage from h, qx, qy into ho, qxo, qyo, interior cells.

    ho = keep*ho + (1 - keep)*(h + dt*rate), likewise q. keep = 0 is a
    forward Euler stage and keep = 1/2 closes SSP-RK2 onto the state the step
    began with. A cell shallower than dry holds no discharge; rounding can
    leave the depth a hair below zero, which is clipped.

    side is the length of a row's x faces, south and north of its y faces,
    area its cell area. The pressure on the cell's faces and the bed slope
    source, both taken at the reconstructed faces, come to -g h times the
    change of level across the cell. On a lon-lat grid the source carries the
    term of the narrowing north face, which cancels too, so still water stays
    still at every latitude.

    The rows are split into bands, at most one per interior row. A thread
    holds the fluxes of one row of its band at a time, so they stay in its
    cache. The y faces between two bands are worked out by both. The caller
    counts the bands: reading the thread count here would keep numba from
    caching the compiled code.
    """
    ny, nx = h.shape
    kind = h.dtype.type
    half, zero, one = kind(0.5), kind(0.0), kind(1.0)
    stage = one - keep
    rows, n = ny - 2 * GHOST, nx - 2 * GHOST
    for band in prange(bands):
        first = GHOST + band * rows // bands
        last = GHOST + (band + 1) * rows // bands
        fx = np.empty((4, n + 1), h.dtype)
        fy = np.empty((2, 4, n), h.dtype)
        _faces(
            _across(h, first),
            _across(w, first),
            _across(v, first),
            _across(u, first),
            g,
            cn,
            fy[first % 2],
        )
        for j in range(first, last):
            _faces(_along(h, j), _along(w, j), _along(u, j), _along(v, j), g, cn, fx)
            _faces(
                _across(h, j + 1),
                _across(w, j + 1),
                _across(v, j + 1),
                _across(u, j + 1),
                g,
                cn,
                fy[(j + 1) % 2],
            )
            fs, fn = fy[j % 2], fy[(j + 1) % 2]
            lx, ls, ln = side[j], south[j], north[j]
            per_area = dt / area[j]
            for k in range(n):
                i = k + GHOST
                east = _slope(w[j, i] - w[j, i - 1], w[j, i + 1] - w[j, i], half, zero)
                up = _slope(w[j, i] - w[j - 1, i], w[j + 1, i] - w[j, i], half, zero)
                weight = g * h[j, i]
                dh = (fx[0, k] - fx[0, k + 1]) * lx + (fs[0, k] * ls - fn[0, k] * ln)
                dqx = (
                    (fx[2, k] - fx[1, k + 1]) * lx
                    + (fs[3, k] * ls - fn[3, k] * ln)
                    - weight * (east + east) * lx
                )
                dqy = (
                    (fx[3, k] - fx[3, k + 1]) * lx
                    + (fs[2, k] * ls - fn[1, k] * ln)
                    - weight * up * (ln + ls)
                )
                d = keep * ho[j, i] + stage * (h[j, i] + per_area * dh)
                px = keep * qxo[j, i] + stage * (qx[j, i] + per_area * dqx)
                py = keep * qyo[j, i] + stage * (qy[j, i] + per_area * dqy)
                ho[j, i] = max(d, zero)
                qxo[j, i] = px if d > dry else zero
                qyo[j, i] = py if d > dry else zero


@numba.njit(cache=True, parallel=True, error_model="numpy")
def speed_limit(h: Array, u: Array, v: Array, dx: Array, dy: float, g: float) -> float:
    """The largest (|u| + c)/dx + (|v| + c)/dy over interior cells.

    A dry cell has no velocity, so it adds nothing.
    """
    ny, nx = h.shape
    kind = h.dtype.type
    zero, one = kind(0.0), kind(1.0)
    rows = np.zeros(ny, h.dtype)
    for j in prange(GHOST, ny - GHOST):
        per_x, per_y = one / dx[j], one / dy
        top = zero
        for i in range(GHOST, nx - GHOST):
            c = np.sqrt(g * h[j, i])
            top = max(top, (abs(u[j, i]) + c) * per_x + (abs(v[j, i]) + c) * per_y)
        rows[j] = top
    return rows.max()


@numba.njit(cache=True, parallel=True, error_model="numpy")
def friction(
    h: Array,
    qx: Array,
    qy: Array,
    u: Array,
    v: Array,
    n: Array,
    dt: float,
    g: float,
    eps: float,
    dry: float,
) -> None:
    """Manning friction as an implicit split step, which cannot reverse flow.

    Cells at or below dry hold no discharge, and skipping them keeps
    h**(4/3) from underflowing to zero under a zero speed. u and v end as
    velocities() would give them, to the last digit: a run read back from a
    checkpoint starts from those.
    """
    ny, nx = h.shape
    kind = h.dtype.type
    zero, one, power = kind(0.0), kind(1.0), kind(4.0 / 3.0)
    root, e4 = kind(np.sqrt(2.0)), eps * eps * eps * eps
    for j in prange(GHOST, ny - GHOST):
        for i in range(GHOST, nx - GHOST):
            d = h[j, i]
            if d > dry and n[j, i] > zero:
                speed = np.sqrt(u[j, i] * u[j, i] + v[j, i] * v[j, i])
                damp = one + dt * g * n[j, i] * n[j, i] * speed / d**power
                scale = _per_depth(d, e4, root, zero, one)
                qx[j, i] /= damp
                qy[j, i] /= damp
                u[j, i] = qx[j, i] * scale
                v[j, i] = qy[j, i] * scale


@numba.njit(cache=True, parallel=True)
def track(h: Array, w: Array, wet: float, hmax: Array, wmax: Array) -> None:
    """Raise the largest depth, and the largest level where wet, so far."""
    ny, nx = h.shape
    for j in prange(GHOST, ny - GHOST):
        for i in range(GHOST, nx - GHOST):
            d = h[j, i]
            level = w[j, i] if d > wet else wmax[j, i]
            hmax[j, i] = max(hmax[j, i], d)
            wmax[j, i] = max(wmax[j, i], level)


@numba.njit(cache=True, parallel=True)
def levels(h: Array, z: Array, w: Array) -> None:
    """w = h + z over the whole padded grid."""
    ny, nx = h.shape
    for j in prange(ny):
        for i in range(nx):
            w[j, i] = h[j, i] + z[j, i]
