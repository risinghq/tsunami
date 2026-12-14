import pytest

from tsunami.source import scaling_rectangle, strasser


def test_rectangle_carries_the_moment_and_stays_below_the_seafloor() -> None:
    deep = scaling_rectangle(8.0, -77.0, -12.0, 40e3, 330.0, 15.0, 90.0)
    shallow = scaling_rectangle(8.0, -77.0, -12.0, 5e3, 330.0, 15.0, 90.0)

    assert deep.depth == 40e3
    assert deep.moment(4.0e10) == pytest.approx(10 ** (1.5 * 8.0 + 9.1))
    assert shallow.top_depth == pytest.approx(1e3)
    assert shallow.slip == deep.slip


def test_the_interface_law_spreads_the_same_moment_over_a_wider_rupture() -> None:
    narrow = scaling_rectangle(9.0, -77.0, -12.0, 40e3, 330.0, 15.0, 90.0)
    wide = scaling_rectangle(
        9.0, -77.0, -12.0, 40e3, 330.0, 15.0, 90.0, scaling=strasser
    )

    assert wide.moment(4.0e10) == pytest.approx(narrow.moment(4.0e10))
    # 10^(0.585 * 9 - 2.477) by 10^(0.351 * 9 - 0.882) km.
    assert wide.length == pytest.approx(613e3, rel=0.01)
    assert wide.width == pytest.approx(189e3, rel=0.01)
    assert wide.slip < narrow.slip
