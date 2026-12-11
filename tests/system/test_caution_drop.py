"""The `caution` drop is made at the entry sensor's first `occupied` report and
is not given back, with every app that has a say in it on one bus
(rails49/.github#88).

`layout`, the scheduler, the dispatcher and the driver on the line of
`test_far_sensor_stop.py`, with `tc49.lib.invariants` held throughout. The
train's only grant is into `b`, so its far signal `b.B` shows `stop`. On this
line the dispatcher grants at `caution`, so the train runs faster than
`caution` because a person lowers that speed after the grant, a change that
holds from the next check of the drop.
"""

import logging

import pytest

from tests.layout.railroad import (
    SETTINGS_WANTED,
    braking,
    levels,
    reads,
    settle,
    speeds,
)
from tests.system.test_far_sensor_stop import TO_GRANTED_S, Railroad, steps

DISPUTED = "tc49/dispatch/state/disputed"

GRANTED = 0.12
"""What a grant at the default `caution`, 30 km/h, writes once reached: 30 over
the 250 km/h assumed at full (rails49/.github#90)."""
LOWERED_KMH = 20
LOWERED = 0.08
"""The `caution` a person sets, in scale km/h, and what it writes."""
FIRST_STEP_DOWN = 0.117
"""What the first step of the drop writes, in the turn of the report: half a
step under 30 km/h, 29.25."""


def running_above_caution() -> Railroad:
    """The train granted into `b` and running at its grant's speed, `caution`
    then set below it. The steps up to that speed are taken out of
    `written`."""
    railroad = Railroad()
    railroad.requests("b.A")
    steps(railroad, TO_GRANTED_S)
    railroad.bus.publish(SETTINGS_WANTED, {"speeds": {"caution": LOWERED_KMH}})
    railroad.bus.drain()
    del railroad.written[:-1]
    assert speeds(railroad.written) == [("3", GRANTED)]
    return railroad


def test_the_drop_is_at_the_first_report_and_a_clear_does_not_give_it_back() -> None:
    railroad = running_above_caution()
    settled = levels(railroad.bus)

    # The same turn, before the confirm time: the first step down.
    reads(railroad.bus, "b.A", "occupied")
    assert speeds(railroad.written) == [("3", GRANTED), ("3", FIRST_STEP_DOWN)]

    # The sensor reads `clear` again before the confirm time: no level stood,
    # and the train goes on down to the lowered speed and keeps it.
    settle(railroad.bus, railroad.app, railroad.clock, after=0.2)
    reads(railroad.bus, "b.A", "clear")
    railroad.settle()
    steps(railroad, 1.0)
    assert speeds(railroad.written)[-1] == ("3", LOWERED)
    lowered = [speed for _addr, speed in speeds(railroad.written)]
    assert lowered == sorted(lowered, reverse=True)
    assert settled == []

    # `layout` counts the head in from the entry sensor's first report, so
    # the far sensor brakes the train to rest. The dispatcher heard no level
    # stand on the entry sensor, so by the order of the move's sensors the
    # far sensor's reading is not the train: it ends no move, and `b` is
    # disputed (#1492).
    railroad.read("b.B")
    railroad.brakes()
    assert speeds(railroad.written)[-1] == ("3", 0.0)
    assert railroad.completed == []
    assert railroad.bus.last_values[DISPUTED]["blocks"] == ["b"]


def test_a_far_occupied_with_no_entry_reading_is_the_arrival_and_is_logged(
    caplog: pytest.LogCaptureFixture,
) -> None:
    """The entry sensor unknown, so the far sensor's reading is the head in
    (#1492)."""
    railroad = running_above_caution()
    reads(railroad.bus, "b.A", "unknown", "a test")
    settle(railroad.bus, railroad.app, railroad.clock, after=0.3)

    with caplog.at_level(logging.INFO, logger="tc49.layout.interface"):
        reads(railroad.bus, "b.B", "occupied")
        settle(railroad.bus, railroad.app, railroad.clock, after=0.25)
        assert railroad.completed == []
        settle(railroad.bus, railroad.app, railroad.clock, after=0.05)

    railroad.brakes()
    assert speeds(railroad.written) == [("3", GRANTED), *braking("3", GRANTED)]
    assert caplog.messages == ["freight arrived at b.B with no reading from b.A"]
    assert len(railroad.completed) == 1
    assert railroad.moving() is False
