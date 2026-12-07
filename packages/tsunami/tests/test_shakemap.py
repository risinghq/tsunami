import gzip
import json
from pathlib import Path

import numpy as np
import pytest

from tsunami import gridfile
from tsunami.strongmotion import (
    Event,
    Observation,
    Regime,
    intensity,
    motion,
    observe,
    read_record,
    shakemap,
    write,
    zhao2006,
)
from tsunami.strongmotion.shakemap import NOISE

DATA = Path(__file__).parent / "data"
G = 9.80665
EVENT = Event(
    number=1,
    origin=np.datetime64("2026-01-01T00:00:00"),
    lon=-76.0,
    lat=-10.0,
    depth=15e3,
    magnitude=6.0,
)


# Rows of OpenQuake's ZHAO06 verification tables (Z06Asc, Z06SInter and
# Z06SSlab MEAN): magnitude, rake, depth km, distance km, Vs30, period, g.
@pytest.mark.parametrize(
    ("regime", "magnitude", "rake", "depth", "distance", "vs30", "period", "expected"),
    [
        ("crustal", 5, 0, 5, 5, 150, 0.0, 0.16227619),
        ("crustal", 7, 90, 20, 60, 500, 0.2, 0.31764442),
        ("crustal", 8, 90, 150, 200, 800, 1.0, 0.14679892),
        ("crustal", 6, -90, 100, 30, 250, 3.0, 0.01660526),
        ("interface", 6, 0, 5, 30, 250, 0.5, 0.12993515),
        ("interface", 8, 0, 100, 5, 500, 0.0, 2.34337735),
        ("interface", 7, 0, 150, 200, 800, 2.0, 0.01070523),
        ("slab", 5, 0, 100, 100, 150, 0.0, 0.02532615),
        ("slab", 8, 0, 20, 10, 500, 0.2, 8.28051567),
        ("slab", 7, 0, 150, 200, 800, 3.0, 0.00548626),
    ],
)
def test_zhao2006_matches_openquake(
    regime: Regime,
    magnitude: float,
    rake: float,
    depth: float,
    distance: float,
    vs30: float,
    period: float,
    expected: float,
) -> None:
    prediction = zhao2006(
        period,
        regime,
        magnitude,
        depth * 1e3,
        np.array([distance * 1e3]),
        vs30,
        reverse=rake == 90,
    )

    assert np.exp(prediction.median[0]) / G == pytest.approx(expected, rel=5e-3)


def test_zhao2006_refuses_a_period_it_has_no_coefficients_for() -> None:
    with pytest.raises(ValueError, match=r"no period 0\.33"):
        zhao2006(0.33, "slab", 7.0, 50e3, np.array([1e5]), 760.0)


def test_intensity_follows_worden_segments_and_clips() -> None:
    # PGA in m/s²: 0.1 cm/s², 10 cm/s², 100 cm/s² and 100 m/s².
    pga = np.array([0.001, 0.1, 1.0, 100.0])

    assert intensity(pga) == pytest.approx([1.0, 1.78 + 1.55, -1.60 + 3.70 * 2, 10.0])


def test_gridfile_round_trips_through_the_scale(tmp_path: Path) -> None:
    lon, lat = np.array([0.0, 1.0, 2.0]), np.array([10.0, 11.0])
    values = np.array([[0.0, 1.5, np.nan], [3.0, -1.0, 2.0]])

    gridfile.write(tmp_path / "g", lon, lat, values, "m")

    header = json.loads((tmp_path / "g.json").read_text())
    raw = np.frombuffer((tmp_path / "g.u16").read_bytes(), "<u2").reshape(2, 3)
    assert (header["south"], header["north"], header["unit"]) == (10.0, 11.0, "m")
    assert raw[1, 2] == gridfile.NODATA
    read = raw[::-1] * header["scale"]
    assert read[0, :2] == pytest.approx([0.0, 1.5], abs=1e-4)
    assert read[1] == pytest.approx([3.0, 0.0, 2.0], abs=1e-4)


def test_observe_takes_the_geometric_mean_of_the_horizontal_peaks(
    tmp_path: Path,
) -> None:
    path = tmp_path / "TOC0A.txt"
    path.write_bytes(gzip.decompress((DATA / "TOC0A_20260847.txt.gz").read_bytes()))
    record = read_record(path)

    observation = observe(record)

    north = motion(record.north, record.step).pga
    east = motion(record.east, record.step).pga
    assert observation.value == pytest.approx(np.sqrt(north * east))
    assert observe(record, period=0.2).value > 0.0


def test_without_stations_the_map_is_the_model() -> None:
    shaking = shakemap(EVENT, "crustal", [])

    row, column = shaking.lat.size // 2, shaking.lon.size // 2
    above = zhao2006(0.0, "crustal", 6.0, 15e3, np.array([15e3]), 760.0)
    assert shaking.lon[column] == pytest.approx(EVENT.lon, abs=0.02)
    assert shaking.median[row, column] == pytest.approx(above.median[0], abs=0.05)
    assert np.all(shaking.sigma == pytest.approx(above.total))


def _far_shift(n: int, residual: float) -> float:
    """Return how far n stations of one residual move the map's far corner."""
    places = [(EVENT.lon + 0.5 + 0.3 * i, EVENT.lat) for i in range(n)]
    first = shakemap(
        EVENT,
        "crustal",
        [Observation(f"S{i}", lon, lat, 1.0) for i, (lon, lat) in enumerate(places)],
    )
    observations = [
        Observation(
            r.observation.station,
            r.observation.lon,
            r.observation.lat,
            r.predicted * np.exp(residual),
        )
        for r in first.residuals
    ]
    shaking = shakemap(EVENT, "crustal", observations)
    model = shakemap(EVENT, "crustal", [])
    # The south-west corner lies far from every station.
    return float(shaking.median[0, 0] - model.median[0, 0])


def test_the_event_term_shrinks_toward_zero_with_few_stations() -> None:
    model = zhao2006(0.0, "crustal", 6.0, 15e3, np.array([1e5]), 760.0)
    tau, phi = model.between, model.within

    for n in (1, 8):
        expected = tau**2 * n * 0.5 / (n * tau**2 + phi**2)
        assert _far_shift(n, 0.5) == pytest.approx(expected, abs=1e-3)


def test_a_station_pulls_its_neighbourhood_toward_its_record() -> None:
    model = shakemap(EVENT, "crustal", [])
    # On a grid node well inside the region, so the grid stays the same.
    row, column = model.lat.size // 2, model.lon.size // 2 + 25
    station = Observation("S", float(model.lon[column]), float(model.lat[row]), 1.0)

    shaking = shakemap(EVENT, "crustal", [station])

    pulled = shaking.median[row, column] - model.median[row, column]
    far = shaking.median[0, 0] - model.median[0, 0]
    residual = shaking.residuals[0].ln
    # Far away only the event term moves the map; at the station kriging
    # adds what it leaves, short of the measurement noise.
    assert pulled == pytest.approx(far + (residual - far) / (1 + NOISE), abs=1e-6)
    assert shaking.sigma[row, column] < shaking.sigma[0, 0]


def test_write_lays_out_grids_stations_and_a_map(tmp_path: Path) -> None:
    station = Observation("S", EVENT.lon + 0.5, EVENT.lat, 0.5)
    write(shakemap(EVENT, "crustal", [station]), tmp_path)
    write(shakemap(EVENT, "crustal", [station], period=0.2), tmp_path)

    assert sorted(p.name for p in tmp_path.iterdir()) == [
        "map.json",
        "mmi.json",
        "mmi.u16",
        "pga-sigma.json",
        "pga-sigma.u16",
        "pga.geojson",
        "pga.json",
        "pga.u16",
        "psa0.2-sigma.json",
        "psa0.2-sigma.u16",
        "psa0.2.geojson",
        "psa0.2.json",
        "psa0.2.u16",
    ]
    stations = json.loads((tmp_path / "pga.geojson").read_text())
    feature = stations["features"][0]
    assert feature["geometry"]["coordinates"] == [station.lon, station.lat]
    assert feature["properties"]["observed"] == 0.5
    assert 1.0 <= feature["properties"]["intensity"] <= 10.0
    spectral = json.loads((tmp_path / "psa0.2.geojson").read_text())
    assert "intensity" not in spectral["features"][0]["properties"]
    spec = json.loads((tmp_path / "map.json").read_text())
    kinds = [layer["kind"] for layer in spec["layers"]]
    assert kinds == ["grid", "contours", "coast", "markers", "markers"]
