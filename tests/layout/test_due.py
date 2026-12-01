"""`LayoutInterface.due()`: the run-clock reading at which the next count comes
due, which is when the loop that owns the app has to call `settle()` next
(rails49/control#1461).

The confirm time is 0.3 s and the clear hold 1 s unless a test sets them.
"""

from tests.layout.railroad import SETTINGS_WANTED, elapse, reads, settle, wired
from tests.layout.test_arrival import FAR, crossing, given

END = "up_w.A"
OTHER = "up_w.B"


def test_with_no_count_running_nothing_is_due() -> None:
    _bus, app, _clock = wired()

    assert app.due() is None


def test_an_occupied_count_is_due_when_the_confirm_time_ends() -> None:
    bus, app, clock = wired()
    elapse(clock, 2.0)

    reads(bus, END, "occupied")

    assert app.due() == 2.3


def test_a_clear_count_is_due_when_the_clear_hold_ends() -> None:
    bus, app, clock = wired()
    reads(bus, END, "occupied")
    settle(bus, app, clock, after=0.5)

    reads(bus, END, "clear")

    assert app.due() == 1.5


def test_of_two_counts_the_sooner_is_due() -> None:
    """A `clear` counting since 0.5 is due at 1.5 and an `occupied` counting
    since 1.0 at 1.3."""
    bus, app, clock = wired()
    reads(bus, END, "occupied")
    settle(bus, app, clock, after=0.5)
    reads(bus, END, "clear")
    elapse(clock, 0.5)

    reads(bus, OTHER, "occupied")

    assert app.due() == 1.3


def test_a_changed_setting_moves_what_is_due() -> None:
    bus, app, clock = wired()
    elapse(clock, 2.0)
    reads(bus, END, "occupied")

    bus.publish(SETTINGS_WANTED, {"confirm_time": 1.5})
    bus.drain()

    assert app.due() == 3.5


def test_an_unknown_report_is_due_when_the_confirm_time_ends() -> None:
    bus, app, clock = wired()
    elapse(clock, 2.0)

    reads(bus, END, "unknown", "a test")

    assert app.due() == 2.3


def test_a_standing_trains_speed_is_due_back_when_the_clear_hold_ends() -> None:
    """The far sensor's first `occupied` report stopped the train. Its `clear`
    is the level already held, and still counts: the train is given its speed
    back once it has stood (rails49/control#1459)."""
    rig = crossing()
    reads(rig.bus, FAR, "occupied")
    elapse(rig.clock, 0.1)

    reads(rig.bus, FAR, "clear")

    assert rig.app.due() == 1.1
    rig.takes_out()
    settle(rig.bus, rig.app, rig.clock, after=1.0)
    assert rig.wrote() == given()
    assert rig.app.due() is None
