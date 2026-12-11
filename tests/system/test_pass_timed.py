"""A pass timed, with every app that has a say in it on one bus
(rails49/.github#90).

On the line of `test_far_sensor_stop.py`: `layout`, the scheduler, the
dispatcher and the driver, in `automatic`, with `tc49.lib.invariants` held
throughout. `freight`, one locomotive at address `3`, is asked from `a` to
`b.A`. Its far signal shows `stop`, so the move is at `caution`, 30 km/h,
written as 0.12 once reached, and no caution drop applies. `b` is 1000 mm
long, and its far sensor's report starts the braking to rest, its first step
27.75 km/h.
"""

import pytest

from tc49.lib.bus import Payload
from tests.layout.railroad import alive, heard, reads, speeds, takes, turns
from tests.system.test_far_sensor_stop import (
    BRAKED,
    GRANTED,
    TO_GRANTED_S,
    TRAIN,
    Railroad,
    steps,
)

PASS_TIMED = "tc49/layout/pass_timed"
STARTED_S = TO_GRANTED_S + 1.0
"""Longer than the start to the grant's speed takes."""


def asked() -> tuple[Railroad, list[tuple[str, Payload]]]:
    """`freight` asked to `b.A` and its move acted on, and every pass timed
    from here on."""
    railroad = Railroad()
    seen = heard(railroad.bus, PASS_TIMED)
    railroad.requests("b.A")
    assert railroad.written, "the train was given no speed"
    return railroad, seen


def test_a_steady_pass_through_a_block_is_published_once() -> None:
    railroad, seen = asked()
    steps(railroad, STARTED_S)

    reads(railroad.bus, "b.A", "occupied")
    steps(railroad, 2.0)
    reads(railroad.bus, "b.B", "occupied")

    assert speeds(railroad.written)[-2:] == [("3", GRANTED), *BRAKED[:1]]
    assert [payload for _topic, payload in seen] == [
        {
            "train": TRAIN,
            "block": "b",
            "entry": "b.A",
            "seconds": pytest.approx(2.0),
            "length": 1000,
            "cars": 1,
            "addr": "3",
            "fraction": 0.12,
        }
    ]


def test_an_entry_report_while_the_start_changes_the_speed_publishes_none() -> None:
    railroad, seen = asked()
    steps(railroad, 1.0)

    reads(railroad.bus, "b.A", "occupied")
    steps(railroad, STARTED_S)
    reads(railroad.bus, "b.B", "occupied")

    assert speeds(railroad.written)[-2:] == [("3", GRANTED), *BRAKED[:1]]
    assert seen == []


def test_a_held_train_whose_lever_changes_between_the_reports_publishes_none() -> None:
    """The lever goes from 30 km/h to 20 and back, so the far report finds
    the speed the entry report found."""
    railroad, seen = asked()
    takes(railroad.bus, TRAIN)
    turns(railroad.bus, TRAIN, 30)
    steps(railroad, STARTED_S)
    assert speeds(railroad.written)[-1] == ("3", GRANTED)

    reads(railroad.bus, "b.A", "occupied")
    for lever in (20, 30):
        alive(railroad.bus)
        turns(railroad.bus, TRAIN, lever)
        steps(railroad, 2.0)
    reads(railroad.bus, "b.B", "occupied")

    assert speeds(railroad.written)[-2:] == [("3", GRANTED), *BRAKED[:1]]
    assert seen == []
