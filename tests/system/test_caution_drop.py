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

from tests.layout.railroad import SETTINGS_WANTED, levels, reads, settle, speeds
from tests.system.test_far_sensor_stop import Railroad

GRANTED = 0.12
"""What a grant at the default `caution`, 30 km/h, writes: 30 over the 250
km/h assumed at full (rails49/.github#90)."""
LOWERED_KMH = 20
LOWERED = 0.08
"""The `caution` a person sets, in scale km/h, and what it writes."""


def running_above_caution() -> Railroad:
    """The train granted into `b` and running, `caution` then set below its
    speed."""
    railroad = Railroad()
    railroad.requests("b.A")
    railroad.bus.publish(SETTINGS_WANTED, {"speeds": {"caution": LOWERED_KMH}})
    railroad.bus.drain()
    assert speeds(railroad.written) == [("3", GRANTED)]
    return railroad


def test_the_drop_is_at_the_first_report_and_a_clear_does_not_give_it_back() -> None:
    railroad = running_above_caution()
    settled = levels(railroad.bus)

    # The same turn, before the confirm time.
    reads(railroad.bus, "b.A", "occupied")
    assert speeds(railroad.written) == [("3", GRANTED), ("3", LOWERED)]

    # The sensor reads `clear` again before the confirm time: no level stood,
    # and the train keeps the lowered speed.
    settle(railroad.bus, railroad.app, railroad.clock, after=0.2)
    reads(railroad.bus, "b.A", "clear")
    railroad.settle()
    assert speeds(railroad.written) == [("3", GRANTED), ("3", LOWERED)]
    assert settled == []

    railroad.read("b.B")
    assert speeds(railroad.written)[-1] == ("3", 0.0)
    assert len(railroad.completed) == 1
    assert railroad.moving() is False


def test_a_far_occupied_with_no_entry_reading_is_the_arrival_and_is_logged(
    caplog: pytest.LogCaptureFixture,
) -> None:
    railroad = running_above_caution()

    with caplog.at_level(logging.INFO, logger="tc49.layout.interface"):
        reads(railroad.bus, "b.B", "occupied")
        settle(railroad.bus, railroad.app, railroad.clock, after=0.25)
        assert railroad.completed == []
        settle(railroad.bus, railroad.app, railroad.clock, after=0.05)

    assert speeds(railroad.written) == [("3", GRANTED), ("3", 0.0)]
    assert caplog.messages == ["freight arrived at b.B with no reading from b.A"]
    assert len(railroad.completed) == 1
    assert railroad.moving() is False
