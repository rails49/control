"""A train runs at the speed asked through its locomotive's speed curve, with
every app that has a say in it on one bus (rails49/.github#90).

`layout`, the scheduler, the dispatcher and the driver on the line of
`test_far_sensor_stop.py`, with `tc49.lib.invariants` held throughout. The
curve rows are published here, as `curves` would. On this line the dispatcher
grants at `caution`, 30 km/h, which is fraction 0.12 on the assumed curve and
0.25 on a straight line to 120 km/h at full.
"""

import pytest

from tests.layout.railroad import SETTINGS_WANTED, fitted, line, reads, speeds
from tests.system.test_far_sensor_stop import TO_GRANTED_S, Railroad, steps


def test_a_train_starts_at_the_fraction_its_curve_gives_for_the_grant() -> None:
    railroad = Railroad()
    fitted(railroad.bus, "3", line(120))

    railroad.requests("b.A")
    steps(railroad, TO_GRANTED_S)

    assert speeds(railroad.written)[-1] == ("3", 0.25)


def test_a_curve_row_changes_the_fraction_at_the_next_speed_change() -> None:
    railroad = Railroad()
    railroad.requests("b.A")
    steps(railroad, TO_GRANTED_S)
    del railroad.written[:-1]
    assert speeds(railroad.written) == [("3", 0.12)]

    # The row arrives while the train runs: nothing is written.
    fitted(railroad.bus, "3", line(120))
    steps(railroad, 1.0)
    assert speeds(railroad.written) == [("3", 0.12)]

    # The `caution` drop is the next speed change, and its first step is on
    # the new curve: 29.25 km/h, then down to 20.
    railroad.bus.publish(SETTINGS_WANTED, {"speeds": {"caution": 20}})
    railroad.bus.drain()
    reads(railroad.bus, "b.A", "occupied")
    assert speeds(railroad.written) == [
        ("3", 0.12),
        ("3", pytest.approx(0.24375, abs=1e-6)),
    ]
    steps(railroad, 1.0)
    assert speeds(railroad.written)[-1] == ("3", pytest.approx(0.1667, abs=1e-4))
