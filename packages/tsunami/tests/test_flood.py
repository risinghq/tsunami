from pathlib import Path

import numpy as np
import pytest

from tsunami.flood import Feed, Flood, G, Grid, Nest, Scheme, Side, cascade

DATA = Path(__file__).parent / "data"


def _strip(z: np.ndarray, rows: int = 3) -> np.ndarray:
    return np.tile(z, (rows, 1))


@pytest.mark.parametrize("scheme", ["chen-noelle", "audusse"])
@pytest.mark.parametrize("spherical", [False, True])
@pytest.mark.parametrize(("dtype", "still"), [(np.float64, 1e-10), (np.float32, 1e-4)])
def test_still_water_stays_still_over_a_rough_partly_dry_bed(
    scheme: Scheme, spherical: bool, dtype: type[np.floating], still: float
) -> None:
    rng = np.random.default_rng(7)
    ny, nx = 30, 40
    y, x = np.mgrid[0:ny, 0:nx]
    z = -20.0 + 0.9 * x + 3.0 * np.sin(y / 2.0) + rng.normal(0.0, 2.0, (ny, nx))
    step = 0.01 if spherical else 1000.0
    # A dry corner cell at sea level holding 1e-300 m, the residue a wet-dry
    # front leaves: Manning's h**(4/3) underflows to zero there.
    z[0, -1] = 0.0
    surface = np.maximum(0.0, z)
    surface[0, -1] = 1e-300
    grid = Grid(z, step, step, x0=-76.0, y0=-60.0, spherical=spherical)
    flood = Flood(
        grid, surface, manning=0.025, sides="wall", scheme=scheme, dtype=dtype
    )
    before = flood.volume()
    flood.run(600.0)
    assert flood.depth.dtype == dtype
    qx, qy = flood.discharge
    assert np.abs(qx).max() < still
    assert np.abs(qy).max() < still
    assert np.abs(flood.level - np.maximum(0.0, z)).max() < still
    assert flood.volume() == pytest.approx(before, rel=1e-3 * still)


@pytest.mark.jit
def test_dam_break_onto_a_dry_bed_matches_ritter() -> None:
    dx, h0, t = 0.01, 1.0, 0.4
    x = np.arange(-4.0, 4.0, dx) + dx / 2
    z = np.zeros_like(x)
    flood = Flood(
        Grid(_strip(z), dx, dx, x0=x[0]),
        _strip(np.where(x < 0.0, h0, 0.0)),
        sides="wall",
        eps=1e-6,
        dry=1e-10,
    )
    before = flood.volume()
    flood.run(t)
    c0 = np.sqrt(G * h0)
    exact = np.clip((2.0 * c0 - x / t) / 3.0, 0.0, c0) ** 2 / G
    exact[x < -c0 * t] = h0
    depth = flood.depth[1]
    assert np.abs(depth - exact).sum() * dx / (3.0 * c0 * t * h0) < 0.01
    edge = 0.01 * h0
    front = x[depth > edge].max()
    assert front == pytest.approx(t * (2.0 * c0 - 3.0 * np.sqrt(G * edge)), rel=0.03)
    assert flood.volume() == pytest.approx(before, rel=1e-12)


@pytest.mark.jit
def test_planar_surface_sloshes_in_a_parabolic_bowl_like_thacker() -> None:
    # Thacker (1981): over z = h0 (x²/a² - 1) a tilted plane stays a plane,
    # w = S cos(ωt) x + a² S² sin²(ωt) / (4 h0), ω = √(2 g h0) / a.
    a, h0, tilt, dx = 1.0, 0.1, 0.05, 0.005
    x = np.arange(-2.0, 2.0, dx) + dx / 2
    z = h0 * (x**2 / a**2 - 1.0)
    flood = Flood(
        Grid(_strip(z), dx, dx, x0=x[0]),
        _strip(np.maximum(tilt * x, z)),
        sides="wall",
        eps=1e-6,
        dry=1e-10,
        wet=1e-6,
    )
    omega = np.sqrt(2.0 * G * h0) / a
    for t in np.array([0.25, 0.5, 1.0]) * 2.0 * np.pi / omega:
        flood.run(t)
        plane = tilt * np.cos(omega * t) * x + (a * tilt * np.sin(omega * t)) ** 2 / (
            4 * h0
        )
        exact = np.maximum(plane - z, 0.0)
        error = np.abs(flood.depth[1] - exact).sum() / exact.sum()
        assert error < 0.03, f"t={t:.2f}s depth error {error:.3f}"


def _bp1_profiles() -> np.ndarray:
    lines = (DATA / "bp1_profiles.txt").read_text().splitlines()[5:]
    rows = [[c for c in line.split("\t") if c] for line in lines]
    return np.array([[float(c) for c in row] for row in rows if len(row) == 9])


COT = 19.85


def _beach(height: float, d: float, manning: float = 0.0) -> tuple[Flood, np.ndarray]:
    """A solitary wave of height/d heading for the 1:19.85 beach of NTHMP BP1 and BP4.

    Returns the model and the cell centres in units of d, with the shoreline at 0.
    """
    dx = 0.05
    gamma = np.sqrt(3.0 * height / 4.0)
    start = COT + np.arccosh(np.sqrt(20.0)) / gamma
    x = np.arange(-12.0, start + 25.0, dx) + dx / 2
    z = np.where(x < COT, -x / COT, -1.0) * d
    eta = height / np.cosh(gamma * (x - start)) ** 2 * d
    flood = Flood(
        Grid(_strip(z), dx * d, dx * d, x0=x[0] * d),
        _strip(np.maximum(eta, z)),
        u=_strip(-np.sqrt(G / d) * eta),
        manning=manning,
        sides=("wall", "open", "wall", "wall"),
        eps=1e-5 * d,
        dry=1e-8 * d,
        wet=1e-5 * d,
    )
    return flood, x


def _runup(flood: Flood, d: float) -> float:
    """Highest bed, over d, that held more than a millimetre per metre of depth."""
    z = flood.level[1] - np.nan_to_num(flood.depth[1])
    return float(np.max(np.where(flood.max_depth[1] > 1e-3 * d, z, 0.0)) / d)


@pytest.mark.jit
def test_solitary_wave_on_a_simple_beach_matches_nthmp_bp1() -> None:
    # NTHMP benchmark 1 (Synolakis 1987): H/d = 0.019 on a 1:19.85 slope.
    # The tolerance is the NTHMP one for analytic cases, 5% of the peak.
    height = 0.019
    flood, x = _beach(height, 1.0)
    tau = np.sqrt(1.0 / G)
    profiles = _bp1_profiles()
    for k, t in enumerate([35, 40, 45, 50, 55, 60, 65, 70]):
        flood.run(t * tau)
        known = ~np.isnan(profiles[:, k + 1])
        exact = profiles[known, k + 1]
        surface = np.interp(profiles[known, 0], x, flood.level[1])
        peak = np.abs(exact).max()
        assert abs(surface.max() - exact.max()) / peak < 0.05, f"t/tau={t}"
    analytic = 2.831 * np.sqrt(COT) * height**1.25
    assert _runup(flood, 1.0) == pytest.approx(analytic, rel=0.05)


@pytest.mark.jit
@pytest.mark.parametrize(
    ("height", "runup", "depth_cm"),
    [
        pytest.param(0.018, 0.075, 29.8, id="non-breaking"),
        pytest.param(0.038, 0.146, 29.86, id="near-breaking"),
        pytest.param(0.188, 0.425, 30.93, id="breaking"),
    ],
)
def test_solitary_wave_runup_matches_the_nthmp_bp4_lab_cases(
    height: float, runup: float, depth_cm: float
) -> None:
    # Rows of Lab_runup.txt (Synolakis 1987) in NTHMP benchmark 4. The
    # tolerance is the NTHMP one for laboratory cases, 10%. Manning 0.01 is
    # smooth concrete; breaking needs friction to lose energy at the front.
    d = depth_cm / 100.0
    flood, _ = _beach(height, d, manning=0.01)
    flood.run(80.0 * np.sqrt(d / G))
    assert _runup(flood, d) == pytest.approx(runup, rel=0.10)


@pytest.mark.jit
@pytest.mark.parametrize("held", [0, 1], ids=["west", "east"])
def test_a_level_side_fills_to_its_level_and_lets_a_wave_out(held: int) -> None:
    # A held level reflects waves and the basin has no friction, so the fill
    # ramps smoothly over many crossings or the basin sloshes for good.
    dx, n = 1.0, 50
    x = np.arange(n) * dx + dx / 2
    z = _strip(np.full(n, -1.0))
    rising, ramp = 0.1, 200.0

    sides: list[Side] = ["wall"] * 4
    sides[held] = lambda t: rising * (1 - np.cos(np.pi * min(t / ramp, 1.0))) / 2
    flood = Flood(Grid(z, dx, dx), 0.0, sides=sides)
    flood.run(ramp + 100.0)
    assert np.abs(flood.level - rising).max() < 0.01 * rising

    # The half of the hump that meets the held side comes back upside down
    # and leaves through the open side with the other half.
    sides[held] = lambda t: 0.0
    sides[1 - held] = "open"
    hump = 0.05 * np.exp(-(((x - x.mean()) / 5.0) ** 2))
    flood = Flood(Grid(z, dx, dx), _strip(hump), sides=sides)
    flood.run(3.0 * n * dx / np.sqrt(G))
    assert np.abs(flood.level).max() < 0.03 * hump.max()


@pytest.mark.parametrize("north", [False, True], ids=["eastward", "northward"])
def test_a_nested_box_passes_the_outer_wave_through_untouched(north: bool) -> None:
    # A small long wave enters a box through a side fed by the analytic outer
    # sea and leaves through an open side into still water. Inside, it must
    # match that sea; after it, the box must be still.
    dx, n, d, a = 1.0, 100, 1.0, 0.005
    c = np.sqrt(G * d)
    x = np.arange(n) * dx + dx / 2
    z = _strip(np.full(n, -d))

    width, lead = 15.0, 45.0

    def wave(at: float | np.ndarray, t: float) -> np.ndarray:
        return np.asarray(a * np.exp(-(((at + lead - c * t) / width) ** 2)))

    def sea(t: float) -> tuple[np.ndarray, float | np.ndarray, float | np.ndarray]:
        level, flow = wave(0.0, t), c / d * wave(0.0, t)
        return (level, 0.0, flow) if north else (level, flow, 0.0)

    ends: list[Side] = [Nest(sea), "open"]
    sides: list[Side] = ["wall", "wall", *ends] if north else [*ends, "wall", "wall"]
    flood = Flood(Grid(z.T if north else z, dx, dx), 0.0, sides=sides)
    flood.run((n / 2 + lead) / c)
    line = flood.level[:, 1] if north else flood.level[1]
    assert np.abs(line - wave(x, flood.t)).max() < 0.06 * a
    flood.run((n + 3 * lead) / c)
    assert np.abs(flood.level).max() < 0.01 * a


@pytest.mark.jit
def test_finer_boxes_fed_by_one_outer_run_carry_the_same_wave() -> None:
    # A hump spreads in an open basin over a still bed. Two boxes three times
    # finer sit on either side of it, each fed along all four sides by the
    # basin run. Averaged back onto the basin's cells, each box must hold the
    # basin's sea while the ring passes through it.
    dx, n, d, a, ratio = 1.0, 80, 1.0, 0.01, 3
    centre = (np.arange(n) + 0.5) * dx
    x, y = np.meshgrid(centre, centre)
    hump = a * np.exp(-(((x - 30.0) ** 2 + (y - 30.0) ** 2) / 6.0**2))
    outer = Flood(Grid(np.full((n, n), -d), dx, dx, dx / 2, dx / 2), hump)

    count, fine = 20, dx / ratio
    # (column, row) of each box's first basin cell, both clear of the hump.
    corners = [(40, 40), (1, 42)]
    feeds, inners = [], []
    for col, row in corners:
        grid = Grid(
            np.full((count * ratio,) * 2, -d),
            fine,
            fine,
            col * dx + fine / 2,
            row * dx + fine / 2,
        )
        feeds.append(Feed(outer, grid))
        inners.append(Flood(grid, 0.0, sides=feeds[-1].sides()))

    worst = [0.0] * len(corners)
    for until in np.arange(5.0, 45.0, 5.0):
        cascade([outer, *inners], feeds, until, every=0.5)
        for i, ((col, row), inner) in enumerate(zip(corners, inners, strict=True)):
            coarse = inner.level.reshape(count, ratio, count, ratio).mean(axis=(1, 3))
            held = outer.level[row : row + count, col : col + count]
            worst[i] = max(worst[i], float(np.abs(coarse - held).max()))
    for i, (col, row) in enumerate(corners):
        peak = float(
            np.abs(outer.max_surface[row : row + count, col : col + count]).max()
        )
        assert peak > 0.1 * a, (col, row)
        assert worst[i] < 0.1 * peak, (col, row)


@pytest.mark.jit
def test_wave_in_the_monai_valley_matches_nthmp_bp7() -> None:
    # NTHMP benchmark 7 (Matsuyama and Tanaka 2001): the 1:400 tank model of
    # the Monai valley, Okushiri 1993. bp7_monai.npz holds the bed in tenths
    # of a millimetre and the incident wave, which enters at the west side;
    # the other sides are tank walls. Lab peaks are the maxima of
    # output_ch5-7-9.xls and the lab run-up is the mean of OBS_RUNUP.txt. The
    # tolerance is the NTHMP one for laboratory cases, 10%.
    data = np.load(DATA / "bp7_monai.npz")
    bed = data["bed"] / 1e4
    wave = data["wave"].astype(np.float64)
    dx = 0.014

    def incident(t: float) -> float:
        return float(np.interp(t, wave[:, 0], wave[:, 1], right=0.0))

    flood = Flood(
        Grid(bed, dx, dx),
        0.0,
        manning=0.01,
        sides=(incident, "wall", "wall", "wall"),
        eps=1e-4,
        dry=1e-8,
        wet=1e-4,
    )
    gauges = {(4.521, 1.196): 0.0369, (4.521, 1.696): 0.0390, (4.521, 2.196): 0.0454}
    cells = [(round(y / dx), round(x / dx)) for x, y in gauges]
    peaks = np.full(len(cells), -np.inf)
    for t in np.arange(0.05, 25.0, 0.05):
        flood.run(t)
        peaks = np.maximum(peaks, [flood.level[c] for c in cells])
    for peak, lab in zip(peaks, gauges.values(), strict=True):
        assert peak == pytest.approx(lab, rel=0.10)
    y, x = np.mgrid[0 : bed.shape[0], 0 : bed.shape[1]] * dx
    valley = (x > 4.9) & (x < 5.45) & (y > 1.6) & (y < 2.3)
    assert bed[valley & (flood.max_depth > 1e-3)].max() == pytest.approx(
        0.0875, rel=0.10
    )
