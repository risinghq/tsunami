import gzip
import io
import json
import urllib.request
from pathlib import Path

import numpy as np
import pytest

from tsunami.observations import fetch
from tsunami.source.geo import Array
from tsunami.strongmotion import (
    events_query,
    motion,
    read_events,
    read_record,
    read_stations,
    record_url,
    report_url,
    rotated,
    rotd50,
    spectrum,
    stations_query,
)
from tsunami.strongmotion.motion import GRAVITY

DATA = Path(__file__).parent / "data"
STEP = 0.01


@pytest.fixture
def record_file(tmp_path: Path) -> Path:
    path = tmp_path / "TOC0A.txt"
    path.write_bytes(gzip.decompress((DATA / "TOC0A_20260847.txt.gz").read_bytes()))
    return path


def wavelet(
    seconds: float = 20.0, frequency: float = 2.0
) -> tuple[Array, Array, Array]:
    """Return a displacement that starts and ends at rest, and its derivatives."""
    t = np.arange(0.0, seconds, STEP)
    omega, width = 2.0 * np.pi * frequency, 1.0
    envelope = np.exp(-(((t - seconds / 2) / width) ** 2))
    displacement = envelope * np.sin(omega * t)
    velocity = np.gradient(displacement, STEP)
    return displacement, velocity, np.gradient(velocity, STEP)


def test_events_and_stations_name_the_record_and_report_addresses() -> None:
    event = read_events(DATA / "aceldat_events.json")[0]
    stations = read_stations(DATA / "aceldat_stations.json")

    assert event.number == 20260847
    assert event.origin == np.datetime64("2026-12-05T21:55:35")
    assert (event.lon, event.lat, event.depth, event.magnitude) == (
        -75.77,
        -7.98,
        15000.0,
        4.6,
    )
    assert [s.channel for s in stations[:2]] == ["TOC0A", "MNZNA"]
    assert record_url(event, stations[0]).endswith(
        "/file/20260847_20261205_215535_TOC0A_PE.txt"
    )
    assert report_url(event).endswith("/file/20260847_20261205_215535.pdf")
    assert json.loads(stations_query(event)) == {"datetime": "20261205_215535"}
    assert json.loads(events_query(2026)) == {"mes": 20, "paginacion": -1, "year": 2026}


def test_fetch_posts_a_query_as_json(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    sent: list[urllib.request.Request] = []

    def answer(request: urllib.request.Request, timeout: float) -> io.BytesIO:
        sent.append(request)
        return io.BytesIO(b'{"events": []}')

    monkeypatch.setattr(urllib.request, "urlopen", answer)
    fetch("https://example.org/events", tmp_path / "events.json", query=b"{}")

    assert sent[0].get_method() == "POST"
    assert sent[0].data == b"{}"
    assert sent[0].get_header("Content-type") == "application/json"


def test_a_record_reads_in_si_and_matches_igp_report(record_file: Path) -> None:
    record = read_record(record_file)

    assert record.station == "TOC0A"
    assert record.start == np.datetime64("2026-12-05T21:55:56")
    assert record.step == 0.02
    assert record.vertical.shape == (2000,)
    # IGP report 2026-0847, table 1, gives TOC0A's PGA in cm/s².
    peaks = [np.abs(c).max() for c in record.components.values()]
    np.testing.assert_allclose(peaks, [0.010290, 0.020541, 0.018823], atol=1e-6)


def test_a_record_cut_short_is_refused(record_file: Path) -> None:
    lines = record_file.read_text(encoding="utf-8").splitlines()
    record_file.write_text("\n".join(lines[:-10]), encoding="utf-8")

    with pytest.raises(ValueError, match="not the 2000 rows"):
        read_record(record_file)


def test_motion_of_a_steady_cosine_matches_its_integrals() -> None:
    amplitude, frequency, seconds = 0.5, 1.0, 60.0
    t = np.arange(0.0, seconds, STEP)
    measured = motion(amplitude * np.cos(2.0 * np.pi * frequency * t), STEP)

    # Switched on at full amplitude, the cosine makes the high-pass ring into
    # the velocity; the wavelet test checks PGV on motion that starts at rest.
    assert measured.pga == pytest.approx(amplitude, rel=0.01)
    assert measured.arias == pytest.approx(
        np.pi / (2 * GRAVITY) * amplitude**2 * seconds / 2, rel=0.01
    )
    assert measured.cav == pytest.approx(2 * amplitude * seconds / np.pi, rel=0.01)
    assert measured.duration == pytest.approx(0.9 * seconds, rel=0.01)


def test_motion_recovers_the_displacement_of_a_wavelet() -> None:
    displacement, velocity, acceleration = wavelet()
    measured = motion(acceleration, STEP)

    assert measured.pgd == pytest.approx(np.abs(displacement).max(), rel=0.01)
    assert measured.pgv == pytest.approx(np.abs(velocity).max(), rel=0.01)


def test_an_oscillator_at_resonance_reaches_its_steady_amplitude() -> None:
    period, damping, amplitude = 1.0, 0.05, 0.2
    t = np.arange(0.0, 60.0, STEP)
    forcing = amplitude * np.sin(2.0 * np.pi * t / period)

    psa = spectrum(forcing, STEP, np.array([period]), damping)

    np.testing.assert_allclose(psa, amplitude / (2.0 * damping), rtol=0.01)


def test_a_stiff_oscillator_follows_the_ground() -> None:
    # 0.02 s is 2 samples at 100 per second, so the record must be resampled.
    _, _, acceleration = wavelet()
    coarse = acceleration[::2]

    psa = spectrum(coarse, 2 * STEP, np.array([0.02]))

    np.testing.assert_allclose(psa, np.abs(coarse).max(), rtol=0.01)


def test_rotd50_of_one_line_of_motion_does_not_depend_on_its_azimuth() -> None:
    _, _, acceleration = wavelet()
    periods = np.array([0.2, 0.5, 1.0])
    along = spectrum(acceleration, STEP, periods)

    for azimuth in np.radians([0.0, 30.0, 77.0]):
        north, east = acceleration * np.cos(azimuth), acceleration * np.sin(azimuth)
        # The median of |cos| over a half turn is cos 45°.
        np.testing.assert_allclose(
            rotd50(north, east, STEP, periods), along * np.sqrt(0.5), rtol=0.01
        )


def test_rotated_peaks_take_percentiles_over_azimuth() -> None:
    first, second = np.array([1.0, 0.0]), np.array([0.0, 0.0])

    assert rotated(first, second, 100.0) == pytest.approx(1.0)
    assert rotated(first, second, 0.0) == pytest.approx(0.0, abs=1e-12)
