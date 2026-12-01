"""The stop test's command line (rails49/.github#90)."""

from typing import Any

import pytest

from tc49.stop_test import cli
from tc49.stop_test.cli import main, sensor_name

DRAWING: dict[str, Any] = {
    "drawing": "line",
    "units": "mm",
    "symbols": {
        "west": {"kind": "block", "length": 1000, "at": [0, 0]},
        "east": {
            "kind": "block",
            "length": 1000,
            "at": [10, 0],
            "sensors": {"B": "cam/east_far"},
        },
    },
}


def test_an_end_the_drawing_names_goes_by_that_name() -> None:
    assert sensor_name(DRAWING, "east.B") == "cam/east_far"


def test_an_end_the_drawing_says_nothing_for_goes_by_its_own() -> None:
    assert sensor_name(DRAWING, "east.A") == "east.A"
    assert sensor_name(DRAWING, "west.B") == "west.B"


def asked(speed: str = "30", runs: str = "30") -> list[str]:
    return [
        "--broker",
        "box:1883",
        "--store",
        "http://box:8081",
        "--occupancy",
        "http://box:8084/live",
        "--train",
        "freight",
        "--between",
        "west",
        "east",
        "--speed",
        speed,
        "--runs",
        runs,
    ]


@pytest.mark.parametrize(
    "argv",
    [asked(speed="0"), asked(speed="501"), asked(runs="0")],
    ids=["speed 0", "speed 501", "runs 0"],
)
def test_a_speed_or_a_count_out_of_range_exits_2_before_connecting(
    argv: list[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    def connects(*args: object, **kwargs: object) -> None:
        raise AssertionError("connected")

    monkeypatch.setattr(cli, "MqttBus", connects)

    with pytest.raises(SystemExit) as exited:
        main(argv)

    assert exited.value.code == 2
