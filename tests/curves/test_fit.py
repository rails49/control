"""A locomotive's speed curve fitted to its measurements (rails49/.github#90,
#1534), read with `speed_at`. In N, 250 km/h is 434.03 mm/s and 120 km/h
208.33 mm/s."""

import random

import pytest

from tc49.curves.fit import fitted, points
from tc49.lib.speed_curve import assumed, said_curve, speed_at, speed_curve


def test_above_the_highest_point_the_curve_runs_to_the_assumed_top() -> None:
    measured = [(0.3, 90.0)] * 10
    assert points(measured) == ((0.3, 90.0),)
    curve = fitted("11", measured, None, "N")
    assert curve.points == ((0.3, 90.0), (1.0, pytest.approx(434.03, abs=0.005)))
    assert curve.top == pytest.approx(434.03, abs=0.005)
    assert curve.measured == 90.0


def test_the_records_top_speed_is_the_assumed_top() -> None:
    curve = fitted("11", [(0.3, 50.0)], 120.0, "N")
    assert curve.points == ((0.3, 50.0), (1.0, pytest.approx(208.33, abs=0.005)))


def test_a_line_through_the_highest_point_above_the_assumed_top_is_the_top() -> None:
    """120 km/h at full is 208.33 mm/s; the line through 90 mm/s at 0.3
    reaches 300 there."""
    curve = fitted("11", [(0.1, 20.0), (0.3, 90.0)], 120.0, "N")
    assert curve.points == ((0.1, 20.0), (0.3, 90.0), (1.0, 300.0))
    assert curve.top == 300.0
    assert curve.measured == 90.0


def test_a_highest_point_at_full_is_the_top() -> None:
    curve = fitted("11", [(0.5, 100.0), (1.0, 250.0)], None, "N")
    assert curve.points == ((0.5, 100.0), (1.0, 250.0))
    assert curve.top == curve.measured == 250.0


def test_the_points_rise_whatever_the_measurements() -> None:
    """35 mm/s at 0.35 falls below 40 at 0.3, so the two are pooled."""
    measured = [(0.3, 40.0), (0.35, 35.0), (0.5, 60.0)]
    low, high = points(measured)
    assert low == pytest.approx((0.325, 37.5))
    assert high == (0.5, 60.0)
    curve = fitted("11", measured, None, "N")
    assert speed_curve(said_curve(curve)) == curve


def test_a_known_curve_is_fitted_within_two_percent() -> None:
    """v(f) = 400 f - 100 f² mm/s, measured with 2% noise at 200 fractions
    from 0.1 to 0.9."""

    def v(fraction: float) -> float:
        return 400 * fraction - 100 * fraction**2

    draw = random.Random(0)
    measured: list[tuple[float, float]] = []
    for _ in range(200):
        fraction = draw.uniform(0.1, 0.9)
        measured.append((fraction, v(fraction) * (1 + draw.gauss(0, 0.02))))
    curve = fitted("11", measured, None, "N")
    for fraction in (0.2, 0.4, 0.6, 0.8):
        assert speed_at(curve.points, fraction) == pytest.approx(v(fraction), rel=0.02)


def test_with_no_measurements_the_curve_is_the_assumed_line() -> None:
    given = fitted("11", [], 120.0, "N")
    assert given == assumed("11", "N", 120.0)
    unknown = fitted("11", [], None, "N")
    assert unknown == assumed("11", "N")
    assert round(speed_at(unknown.points, 1.0), 2) == 434.03
    assert given.measurements == unknown.measurements == 0
    assert given.measured is unknown.measured is None


def test_the_count_is_every_measurement() -> None:
    curve = fitted("11", [(0.5, 100.0)] * 7 + [(0.8, 150.0)] * 5, None, "N")
    assert curve.measurements == 12


@pytest.mark.parametrize(
    "bin_mates", [(0.95, 1.0), (0.15, 0.199), (0.35, 0.36), (0.6, 0.64), (0.7, 0.74)]
)
def test_measurements_in_one_bin_of_the_store_give_one_point(
    bin_mates: tuple[float, float],
) -> None:
    """The store keeps measurements by the same bins (#1536)."""
    low, high = bin_mates
    assert points([(low, 100.0), (high, 200.0)]) == (((low + high) / 2, 150.0),)
