"""A train run nose-first into a terminal block backs out of it, with every
app that has a say in it on one bus (#1489).

The railroad is `test_far_sensor_stop.py`'s line of four blocks, `d` being
terminal: its B end is the buffer. `freight` runs from `a` into `d` nose to
the buffer, and then back to `c`, out through the end it came in by. The
locomotive's direction on the way back is the reverse of the one it had on
the way in (ADR-0084).
"""

from tc49.scheduler.scheduler import FACING
from tests.layout.railroad import runs, speeds
from tests.system.test_far_sensor_stop import TRAIN, Railroad

STEP_S = 3.0
"""Long enough for the grant's speed to be reached under momentum."""


def enters(railroad: Railroad, behind: str, ahead: str) -> None:
    """The train passing from the sensor `behind` into the block whose end
    `ahead` is, as far as that block's other sensor, with time for its speed
    to be reached."""
    far = f"{ahead[:-1]}{'B' if ahead.endswith('A') else 'A'}"
    railroad.read(ahead)
    railroad.read(behind, "clear")
    runs(railroad.bus, railroad.app, railroad.clock, STEP_S)
    railroad.read(ahead, "clear")
    railroad.read(far)


def facing(railroad: Railroad) -> str:
    return str(railroad.bus.last_values[FACING]["facing"][TRAIN])


def test_a_train_run_nose_first_into_a_terminal_block_backs_out_of_it() -> None:
    railroad = Railroad()

    railroad.requests("d.A")
    runs(railroad.bus, railroad.app, railroad.clock, STEP_S)
    enters(railroad, "a.B", "b.A")
    enters(railroad, "b.B", "c.A")
    enters(railroad, "c.B", "d.A")
    assert len(railroad.completed) == 1
    assert facing(railroad) == "d.A-to-B"
    out = [speed for _addr, speed in speeds(railroad.written) if speed != 0.0]
    assert out and all(speed > 0 for speed in out)
    railroad.written.clear()

    railroad.requests("c.B")
    runs(railroad.bus, railroad.app, railroad.clock, STEP_S)
    railroad.read("d.A")
    railroad.read("d.B", "clear")
    enters(railroad, "d.A", "c.B")
    assert len(railroad.completed) == 2
    assert facing(railroad) == "c.A-to-B"
    back = [speed for _addr, speed in speeds(railroad.written) if speed != 0.0]
    assert back and all(speed < 0 for speed in back)
