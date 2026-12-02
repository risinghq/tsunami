import pytest

from tsunami.source import scaling_rectangle


def test_rectangle_carries_the_moment_and_stays_below_the_seafloor() -> None:
    deep = scaling_rectangle(8.0, -77.0, -12.0, 40e3, 330.0, 15.0, 90.0)
    shallow = scaling_rectangle(8.0, -77.0, -12.0, 5e3, 330.0, 15.0, 90.0)

    assert deep.depth == 40e3
    assert deep.moment(4.0e10) == pytest.approx(10 ** (1.5 * 8.0 + 9.1))
    assert shallow.top_depth == pytest.approx(1e3)
    assert shallow.slip == deep.slip
