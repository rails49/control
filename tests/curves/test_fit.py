"""A locomotive's speed curve fitted to its measurements (rails49/.github#90),
read with `speed_at`."""

import random

import pytest

from tc49.curves.fit import fitted, points
from tc49.lib.speed_curve import assumed, said_curve, speed_at, speed_curve


def test_above_the_highest_point_the_line_runs_from_the_origin_through_it() -> None:
    measured = [(0.3, 90.0)] * 10
    assert points(measured) == ((0.3, 90.0),)
    curve = fitted("11", measured, [], None, "N")
    assert speed_at(curve.forward, 0.6) == 180.0
    assert curve.top == 300.0


def test_the_points_rise_whatever_the_measurements() -> None:
    """35 mm/s at 0.35 falls below 40 at 0.3, so the two are pooled."""
    measured = [(0.3, 40.0), (0.35, 35.0), (0.5, 60.0)]
    low, high = points(measured)
    assert low == pytest.approx((0.325, 37.5))
    assert high == (0.5, 60.0)
    curve = fitted("11", measured, [], None, "N")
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
    curve = fitted("11", measured, [], None, "N")
    for fraction in (0.2, 0.4, 0.6, 0.8):
        assert speed_at(curve.forward, fraction) == pytest.approx(v(fraction), rel=0.02)


def test_a_direction_with_no_measurements_takes_the_others_curve() -> None:
    measured = [(0.2, 50.0), (0.6, 120.0)]
    forward_only = fitted("11", measured, [], None, "N")
    assert forward_only.reverse == forward_only.forward == ((0.2, 50.0), (0.6, 120.0))
    reverse_only = fitted("11", [], measured, None, "N")
    assert reverse_only.forward == reverse_only.reverse == ((0.2, 50.0), (0.6, 120.0))


def test_with_no_measurements_the_curve_is_the_assumed_line() -> None:
    given = fitted("11", [], [], 120.0, "N")
    assert given == assumed("11", "N", 120.0)
    unknown = fitted("11", [], [], None, "N")
    assert unknown == assumed("11", "N")
    assert round(speed_at(unknown.forward, 1.0), 2) == 434.03
    assert given.measurements == unknown.measurements == 0


def test_the_count_is_both_ways_and_the_top_the_lower_way() -> None:
    """Forward reaches 100 mm/s at 0.5, so 200 at 1; reverse 150 at 1."""
    curve = fitted("11", [(0.5, 100.0)] * 7, [(1.0, 150.0)] * 5, None, "N")
    assert curve.measurements == 12
    assert curve.top == 150.0
