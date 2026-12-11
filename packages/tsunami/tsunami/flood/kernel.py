"""One stage of the flood scheme, compiled by numba and parallel over rows.

Arrays carry two ghost cells on every side. Index [j, i] of a face array is
the face west of cell i (x faces) or south of row j (y faces), counted over
the padded cells. Each face stores four fluxes: mass, the normal momentum
seen by the cell before it, the same seen by the cell after it, and the
tangential momentum. The two normal values differ by the hydrostatic
reconstruction's interface source, which is what keeps the lake at rest.
"""

import numba
import numpy as np

from tsunami.source.geo import Array

prange = numba.prange

GHOST = 2

WALL = 0
LEVEL = 1
OPEN = 2


@numba.njit(cache=True, inline="always")
def _minmod(a: float, b: float) -> float:
    if a * b <= 0.0:
        return 0.0
    return a if abs(a) < abs(b) else b


@numba.njit(cache=True, inline="always")
def _hll(hl: float, ul: float, hr: float, ur: float, g: float) -> tuple[float, float]:
    """Mass and normal momentum flux between two states (Toro 2001, 10.3)."""
    if hl <= 0.0 and hr <= 0.0:
        return 0.0, 0.0
    cl = np.sqrt(g * hl)
    cr = np.sqrt(g * hr)
    if hl <= 0.0:
        sl = ur - 2.0 * cr
        sr = ur + cr
    elif hr <= 0.0:
        sl = ul - cl
        sr = ul + 2.0 * cl
    else:
        root = 0.5 * (cl + cr) + 0.25 * (ul - ur)
        cs = max(root, 0.0)
        us = 0.5 * (ul + ur) + cl - cr
        sl = min(ul - cl, us - cs)
        sr = max(ur + cr, us + cs)
    ql = hl * ul
    qr = hr * ur
    fl = ql * ul + 0.5 * g * hl * hl
    fr = qr * ur + 0.5 * g * hr * hr
    if sl >= 0.0:
        return ql, fl
    if sr <= 0.0:
        return qr, fr
    span = sr - sl
    mass = (sr * ql - sl * qr + sl * sr * (hr - hl)) / span
    momentum = (sr * fl - sl * fr + sl * sr * (qr - ql)) / span
    return mass, momentum


@numba.njit(cache=True, inline="always")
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
        hm = max(0.0, min(wl - zf, hl))
        hp = max(0.0, min(wr - zf, hr))
    else:
        zf = max(zl, zr)
        hm = max(0.0, wl - zf)
        hp = max(0.0, wr - zf)
    mass, momentum = _hll(hm, ul, hp, ur, g)
    if chen_noelle:
        left = momentum + 0.5 * g * (hl + hm) * (zf - zl)
        right = momentum + 0.5 * g * (hr + hp) * (zf - zr)
    else:
        left = momentum + 0.5 * g * (hl * hl - hm * hm)
        right = momentum + 0.5 * g * (hr * hr - hp * hp)
    tangent = mass * (vl if mass > 0.0 else vr)
    return mass, left, right, tangent


@numba.njit(cache=True, parallel=True)
def velocities(h: Array, qx: Array, qy: Array, eps: float, u: Array, v: Array) -> None:
    """Velocity from discharge, bounded as h goes to zero (Kurganov 2007)."""
    ny, nx = h.shape
    e4 = eps**4
    for j in prange(ny):
        for i in range(nx):
            d = h[j, i]
            d4 = d**4
            scale = np.sqrt(2.0) * d / np.sqrt(d4 + max(d4, e4)) if d > 0.0 else 0.0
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


@numba.njit(cache=True, parallel=True)
def x_faces(
    h: Array, w: Array, u: Array, v: Array, g: float, cn: bool, out: Array
) -> None:
    """Fluxes through the x faces of the interior rows, into out[4, ny, nx]."""
    ny, nx = h.shape
    for j in prange(GHOST, ny - GHOST):
        for i in range(GHOST, nx - GHOST + 1):
            a = i - 1
            sh = 0.5 * _minmod(h[j, a] - h[j, a - 1], h[j, i] - h[j, a])
            sw = 0.5 * _minmod(w[j, a] - w[j, a - 1], w[j, i] - w[j, a])
            su = 0.5 * _minmod(u[j, a] - u[j, a - 1], u[j, i] - u[j, a])
            sv = 0.5 * _minmod(v[j, a] - v[j, a - 1], v[j, i] - v[j, a])
            th = 0.5 * _minmod(h[j, i] - h[j, a], h[j, i + 1] - h[j, i])
            tw = 0.5 * _minmod(w[j, i] - w[j, a], w[j, i + 1] - w[j, i])
            tu = 0.5 * _minmod(u[j, i] - u[j, a], u[j, i + 1] - u[j, i])
            tv = 0.5 * _minmod(v[j, i] - v[j, a], v[j, i + 1] - v[j, i])
            mass, left, right, tangent = _face(
                h[j, a] + sh,
                w[j, a] + sw,
                u[j, a] + su,
                v[j, a] + sv,
                h[j, i] - th,
                w[j, i] - tw,
                u[j, i] - tu,
                v[j, i] - tv,
                g,
                cn,
            )
            out[0, j, i] = mass
            out[1, j, i] = left
            out[2, j, i] = right
            out[3, j, i] = tangent


@numba.njit(cache=True, parallel=True)
def y_faces(
    h: Array, w: Array, u: Array, v: Array, g: float, cn: bool, out: Array
) -> None:
    """Fluxes through the y faces of the interior columns, into out[4, ny, nx].

    The normal velocity is v and the tangential one u.
    """
    ny, nx = h.shape
    for j in prange(GHOST, ny - GHOST + 1):
        a = j - 1
        for i in range(GHOST, nx - GHOST):
            sh = 0.5 * _minmod(h[a, i] - h[a - 1, i], h[j, i] - h[a, i])
            sw = 0.5 * _minmod(w[a, i] - w[a - 1, i], w[j, i] - w[a, i])
            su = 0.5 * _minmod(u[a, i] - u[a - 1, i], u[j, i] - u[a, i])
            sv = 0.5 * _minmod(v[a, i] - v[a - 1, i], v[j, i] - v[a, i])
            th = 0.5 * _minmod(h[j, i] - h[a, i], h[j + 1, i] - h[j, i])
            tw = 0.5 * _minmod(w[j, i] - w[a, i], w[j + 1, i] - w[j, i])
            tu = 0.5 * _minmod(u[j, i] - u[a, i], u[j + 1, i] - u[j, i])
            tv = 0.5 * _minmod(v[j, i] - v[a, i], v[j + 1, i] - v[j, i])
            mass, left, right, tangent = _face(
                h[a, i] + sh,
                w[a, i] + sw,
                v[a, i] + sv,
                u[a, i] + su,
                h[j, i] - th,
                w[j, i] - tw,
                v[j, i] - tv,
                u[j, i] - tu,
                g,
                cn,
            )
            out[0, j, i] = mass
            out[1, j, i] = left
            out[2, j, i] = right
            out[3, j, i] = tangent


@numba.njit(cache=True, parallel=True)
def rates(
    h: Array,
    w: Array,
    fx: Array,
    fy: Array,
    side: Array,
    south: Array,
    north: Array,
    area: Array,
    g: float,
    dh: Array,
    dqx: Array,
    dqy: Array,
) -> None:
    """Time derivative of every interior cell from its face fluxes.

    side is the length of a row's x faces, south and north of its y faces,
    area its cell area. The bed slope source is centred in the cell on its
    reconstructed faces; on a lon-lat grid it carries the term of the
    narrowing north face, so still water stays still at every latitude.
    """
    ny, nx = h.shape
    for j in prange(GHOST, ny - GHOST):
        lx = side[j]
        ls = south[j]
        ln = north[j]
        a = area[j]
        for i in range(GHOST, nx - GHOST):
            sh = 0.5 * _minmod(h[j, i] - h[j, i - 1], h[j, i + 1] - h[j, i])
            sw = 0.5 * _minmod(w[j, i] - w[j, i - 1], w[j, i + 1] - w[j, i])
            he = h[j, i] + sh
            hw = h[j, i] - sh
            slope_x = (w[j, i] + sw - he) - (w[j, i] - sw - hw)
            th = 0.5 * _minmod(h[j, i] - h[j - 1, i], h[j + 1, i] - h[j, i])
            tw = 0.5 * _minmod(w[j, i] - w[j - 1, i], w[j + 1, i] - w[j, i])
            hn = h[j, i] + th
            hs = h[j, i] - th
            slope_y = (w[j, i] + tw - hn) - (w[j, i] - tw - hs)
            sx = -g * 0.5 * (he + hw) * slope_x * lx
            sy = -g * 0.5 * (hn + hs) * slope_y * 0.5 * (ln + ls) + 0.25 * g * (
                hn * hn + hs * hs
            ) * (ln - ls)
            dh[j, i] = (
                -(fx[0, j, i + 1] - fx[0, j, i]) * lx
                - (fy[0, j + 1, i] * ln - fy[0, j, i] * ls)
            ) / a
            dqx[j, i] = (
                -(fx[1, j, i + 1] - fx[2, j, i]) * lx
                - (fy[3, j + 1, i] * ln - fy[3, j, i] * ls)
                + sx
            ) / a
            dqy[j, i] = (
                -(fx[3, j, i + 1] - fx[3, j, i]) * lx
                - (fy[1, j + 1, i] * ln - fy[2, j, i] * ls)
                + sy
            ) / a


@numba.njit(cache=True, parallel=True)
def speed_limit(h: Array, u: Array, v: Array, dx: Array, dy: float, g: float) -> float:
    """The largest (|u| + c)/dx + (|v| + c)/dy over interior cells."""
    ny, nx = h.shape
    rows = np.zeros(ny)
    for j in prange(GHOST, ny - GHOST):
        top = 0.0
        for i in range(GHOST, nx - GHOST):
            if h[j, i] > 0.0:
                c = np.sqrt(g * h[j, i])
                top = max(top, (abs(u[j, i]) + c) / dx[j] + (abs(v[j, i]) + c) / dy)
        rows[j] = top
    return rows.max()


@numba.njit(cache=True, parallel=True)
def combine(
    h: Array,
    qx: Array,
    qy: Array,
    h0: Array,
    qx0: Array,
    qy0: Array,
    dh: Array,
    dqx: Array,
    dqy: Array,
    dt: float,
    keep: float,
    dry: float,
) -> None:
    """h = keep*h0 + (1 - keep)*(h + dt*dh), likewise q, on interior cells.

    keep = 0 is a forward Euler stage and keep = 1/2 closes SSP-RK2. A cell
    shallower than dry holds no discharge; rounding can leave h a hair
    below zero, which is clipped.
    """
    ny, nx = h.shape
    stage = 1.0 - keep
    for j in prange(GHOST, ny - GHOST):
        for i in range(GHOST, nx - GHOST):
            d = keep * h0[j, i] + stage * (h[j, i] + dt * dh[j, i])
            if d <= dry:
                h[j, i] = max(d, 0.0)
                qx[j, i] = 0.0
                qy[j, i] = 0.0
            else:
                h[j, i] = d
                qx[j, i] = keep * qx0[j, i] + stage * (qx[j, i] + dt * dqx[j, i])
                qy[j, i] = keep * qy0[j, i] + stage * (qy[j, i] + dt * dqy[j, i])


@numba.njit(cache=True, parallel=True)
def friction(
    h: Array,
    qx: Array,
    qy: Array,
    u: Array,
    v: Array,
    n: Array,
    dt: float,
    g: float,
    dry: float,
) -> None:
    """Manning friction as an implicit split step, which cannot reverse flow.

    Cells at or below dry hold no discharge, and skipping them keeps
    h**(4/3) from underflowing to zero under a zero speed.
    """
    ny, nx = h.shape
    for j in prange(GHOST, ny - GHOST):
        for i in range(GHOST, nx - GHOST):
            d = h[j, i]
            if d > dry and n[j, i] > 0.0:
                speed = np.sqrt(u[j, i] ** 2 + v[j, i] ** 2)
                damp = 1.0 + dt * g * n[j, i] ** 2 * speed / d ** (4.0 / 3.0)
                qx[j, i] /= damp
                qy[j, i] /= damp


@numba.njit(cache=True, parallel=True)
def track(h: Array, w: Array, wet: float, hmax: Array, wmax: Array) -> None:
    """Raise the largest depth, and the largest level where wet, so far."""
    ny, nx = h.shape
    for j in prange(GHOST, ny - GHOST):
        for i in range(GHOST, nx - GHOST):
            d = h[j, i]
            if d > hmax[j, i]:
                hmax[j, i] = d
            if d > wet and w[j, i] > wmax[j, i]:
                wmax[j, i] = w[j, i]


@numba.njit(cache=True, parallel=True)
def levels(h: Array, z: Array, w: Array) -> None:
    """w = h + z over the whole padded grid."""
    ny, nx = h.shape
    for j in prange(ny):
        for i in range(nx):
            w[j, i] = h[j, i] + z[j, i]
