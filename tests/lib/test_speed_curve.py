"""A locomotive's speed curve: the row `tc49/curves/state/curve/<addr>`, how
it is read, and the fraction that gives a speed (rails49/.github#90)."""

import json

import pytest

from tc49.lib.roster import FORWARD, REVERSE
from tc49.lib.settings import SCALE_RATIOS, kmh, mm_per_s
from tc49.lib.speed_curve import (
    SpeedCurve,
    assumed,
    fraction_for,
    said_curve,
    speed_at,
    speed_curve,
    top_speed,
)

CURVE = SpeedCurve(
    addr="11",
    forward=((0.5, 100.0),),
    reverse=((0.25, 25.0), (1.0, 400.0)),
    measurements=7,
    top=200.0,
)


def test_a_speed_reads_as_the_fraction_on_the_forward_points() -> None:
    """Below the one point on the line from the origin to it, and past it on
    the same line carried on, up to fraction 1."""
    assert fraction_for(CURVE, 50.0, FORWARD) == 0.25
    assert fraction_for(CURVE, 100.0, FORWARD) == 0.5
    assert fraction_for(CURVE, 150.0, FORWARD) == 0.75
    assert fraction_for(CURVE, 250.0, FORWARD) == 1.0


def test_a_speed_reads_as_the_fraction_on_the_reverse_points() -> None:
    """Between two points on the line joining them."""
    assert fraction_for(CURVE, 25.0, REVERSE) == 0.25
    assert fraction_for(CURVE, 212.5, REVERSE) == 0.625


def test_no_speed_is_fraction_zero_either_way() -> None:
    assert fraction_for(CURVE, 0.0, FORWARD) == 0.0
    assert fraction_for(CURVE, 0.0, REVERSE) == 0.0
    assert fraction_for(CURVE, -5.0, FORWARD) == 0.0


def test_the_speed_at_a_fraction_is_the_inverse() -> None:
    assert speed_at(CURVE.forward, 0.25) == 50.0
    assert speed_at(CURVE.forward, 0.5) == 100.0
    assert speed_at(CURVE.forward, 0.75) == 150.0
    assert speed_at(CURVE.reverse, 0.25) == 25.0
    assert speed_at(CURVE.reverse, 0.625) == 212.5
    assert speed_at(CURVE.forward, 0.0) == 0.0


def test_the_top_speed_is_the_lower_of_the_two_ways() -> None:
    assert top_speed(CURVE.forward, CURVE.reverse) == 200.0


@pytest.mark.parametrize("scale", SCALE_RATIOS)
def test_kmh_is_the_inverse_of_mm_per_s(scale: str) -> None:
    assert kmh(mm_per_s(60, scale), scale) == pytest.approx(60)


def test_the_assumed_curve_runs_250_kmh_at_full_speed() -> None:
    """In N, 250 km/h is 434.03 mm/s, so 60 km/h is about a quarter of it."""
    curve = assumed("11", "N")
    assert curve.addr == "11"
    assert curve.forward == curve.reverse == ((1.0, pytest.approx(434.03, abs=0.005)),)
    assert curve.measurements == 0
    assert curve.top == pytest.approx(434.03, abs=0.005)
    assert fraction_for(curve, mm_per_s(60, "N"), FORWARD) == pytest.approx(0.24)


def test_a_said_curve_reads_back_as_itself() -> None:
    assert speed_curve(said_curve(CURVE)) == CURVE


def test_a_said_curve_reads_back_after_a_json_round_trip() -> None:
    payload = json.loads(json.dumps({"at": 12.5, **said_curve(CURVE)}))
    assert speed_curve(payload) == CURVE


def test_a_said_curve_carries_points_as_lists() -> None:
    assert said_curve(CURVE) == {
        "addr": "11",
        "forward": [[0.5, 100.0]],
        "reverse": [[0.25, 25.0], [1.0, 400.0]],
        "measurements": 7,
        "top": 200.0,
    }


def test_whole_numbers_are_numbers_in_a_point_and_in_top() -> None:
    payload = {**said_curve(CURVE), "forward": [[1, 300]], "top": 300}
    curve = speed_curve(payload)
    assert curve is not None
    assert curve.forward == ((1.0, 300.0),)
    assert curve.top == 300.0


def _with(**fields: object) -> dict[str, object]:
    return {**said_curve(CURVE), **fields}


def test_a_payload_that_is_not_an_object_is_no_curve() -> None:
    for payload in ("curve", None, [said_curve(CURVE)]):
        assert speed_curve(payload) is None, payload


def test_a_curve_with_no_address_is_no_curve() -> None:
    payload = said_curve(CURVE)
    del payload["addr"]
    assert speed_curve(payload) is None
    assert speed_curve(_with(addr="")) is None
    assert speed_curve(_with(addr=11)) is None


def test_a_way_with_no_points_is_no_curve() -> None:
    assert speed_curve(_with(forward=[])) is None
    assert speed_curve(_with(reverse=None)) is None
    assert speed_curve(_with(reverse=[0.5, 100.0])) is None  # one point, unwrapped
    payload = said_curve(CURVE)
    del payload["forward"]
    assert speed_curve(payload) is None


def test_a_point_that_is_not_two_numbers_is_no_curve() -> None:
    for point in ([0.5], [0.5, 100.0, 1.0], (0.5, "100"), {"0.5": 100.0}):
        assert speed_curve(_with(forward=[point])) is None, point


def test_a_boolean_is_not_a_number() -> None:
    """JSON `true` is an `int` in Python and would otherwise be fraction 1."""
    assert speed_curve(_with(forward=[[True, 100.0]])) is None
    assert speed_curve(_with(forward=[[0.5, True]])) is None
    assert speed_curve(_with(top=True)) is None


def test_a_number_that_is_not_finite_is_no_curve() -> None:
    nan, inf = float("nan"), float("inf")
    assert speed_curve(_with(forward=[[nan, 100.0]])) is None
    assert speed_curve(_with(forward=[[0.5, nan]])) is None
    assert speed_curve(_with(forward=[[0.5, inf]])) is None
    assert speed_curve(_with(top=nan)) is None
    assert speed_curve(_with(top=inf)) is None


def test_a_fraction_outside_zero_to_one_is_no_curve() -> None:
    assert speed_curve(_with(forward=[[0, 100.0]])) is None
    assert speed_curve(_with(forward=[[1.5, 100.0]])) is None
    assert speed_curve(_with(forward=[[-0.5, 100.0]])) is None


def test_a_speed_not_above_zero_is_no_curve() -> None:
    assert speed_curve(_with(forward=[[0.5, 0.0]])) is None
    assert speed_curve(_with(forward=[[0.5, -100.0]])) is None


def test_a_falling_fraction_is_no_curve() -> None:
    assert speed_curve(_with(reverse=[[1.0, 25.0], [0.25, 400.0]])) is None
    assert speed_curve(_with(reverse=[[0.25, 25.0], [0.25, 400.0]])) is None


def test_a_falling_speed_is_no_curve() -> None:
    assert speed_curve(_with(reverse=[[0.25, 400.0], [1.0, 25.0]])) is None
    assert speed_curve(_with(reverse=[[0.25, 25.0], [1.0, 25.0]])) is None


def test_measurements_that_are_not_a_whole_number_from_zero_are_no_curve() -> None:
    for measurements in (2.5, 2.0, -1, True, "7", None):
        assert speed_curve(_with(measurements=measurements)) is None, measurements


def test_a_top_that_is_not_a_speed_is_no_curve() -> None:
    for top in (0, -200.0, "200", None):
        assert speed_curve(_with(top=top)) is None, top


def test_a_top_is_read_as_stated() -> None:
    """Not checked against the points: `curves` writes it from them."""
    curve = speed_curve(_with(top=123.0))
    assert curve is not None
    assert curve.top == 123.0
