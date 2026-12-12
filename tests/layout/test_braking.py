"""A train `layout` drives with no further move brakes to rest at the final
braking rate from its far sensor's first `occupied` report, and one a
throttle holds is written `0.0` at once: the cases the system tests are too
coarse for (`tests/system/test_far_sensor_stop.py`, rails49/.github#90).

Run on the line of `test_arrival.py`, a train standing in `w` with its nose to
`w.B`. No aspect names an end, so every far signal reads `stop` and the train
runs at the stopping speed, 30 km/h (#1659). No curve row
is published, so each row is the km/h over the 250 km/h assumed at full. At
45 km/h per second a step takes 4.5 km/h off, the first step half that: from
30 km/h a first step to 27.75 in the turn of the far sensor's report, and 7
more a tenth of a second apart, the last writing `0.0`.
"""

import pytest

from tc49.lib.inventory import AUTOMATIC, MANUAL
from tests.layout.railroad import (
    OVERDUE,
    POWER_WANTED,
    SETTINGS_WANTED,
    drains,
    faces,
    fitted,
    gives,
    heard,
    line,
    reads,
    removed,
    settle,
    stand,
    switches,
    takes,
    turns,
)
from tests.layout.test_arrival import (
    ENTRY,
    FAR,
    MOVE_WITHDRAWN,
    THE_MOVE_BACK,
    WITHDRAW_WANTED,
    Rig,
)
from tests.layout.test_momentum import car, kmh, rated_roster

KMH = 30
BRAKED = [27.75, 23.25, 18.75, 14.25, 9.75, 5.25, 0.75, 0.0]
"""What the braking from 30 km/h writes: in the turn of the report, then one
step each tenth of a second."""
STEPS = 7
"""The steps of that braking after its first."""
ROUNDED = 0.001
"""What a row, a fraction rounded to six places, may put a speed in km/h out
by."""


def approx(written: list[float]) -> list[object]:
    return [pytest.approx(speed, abs=ROUNDED) for speed in written]


def running(rig: Rig) -> Rig:
    """The train run up to its 30 km/h, the steps taken out."""
    rig.runs(3.0)
    assert kmh(rig)[-1] == KMH
    rig.takes_out()
    return rig


def braking(taken: bool = False) -> Rig:
    """A train into `x` at 30 km/h whose far sensor has just reported: the
    first step of its braking written and taken out. Where `taken`, a
    throttle takes it after the report, the braking under way."""
    rig = Rig(far_clear=False)
    rig.crosses("x")
    running(rig)
    reads(rig.bus, ENTRY, "occupied")
    reads(rig.bus, FAR, "occupied")
    assert kmh(rig) == approx(BRAKED[:1])
    rig.takes_out()
    if taken:
        takes(rig.bus, rig.train)
    return rig


def brakes_on(rig: Rig) -> None:
    """Nothing written in this turn, and the braking under way going on to
    its `0.0`."""
    assert kmh(rig) == []
    rig.runs(1.0)
    assert kmh(rig) == approx(BRAKED[1:])


def powers(rig: Rig, word: str) -> None:
    rig.bus.publish(POWER_WANTED, {"power": word})
    rig.bus.drain()


# -- the braking ------------------------------------------------------------------


def test_a_train_brakes_at_the_final_braking_rate_from_the_far_sensors_report() -> None:
    """27.75 in the turn of the report, 4.5 km/h less each tenth of a second,
    and `0.0` 0.7 s after the report."""
    rig = Rig(far_clear=False)
    rig.crosses("x")
    running(rig)
    reads(rig.bus, ENTRY, "occupied")

    reads(rig.bus, FAR, "occupied")
    assert kmh(rig) == approx(BRAKED[:1])
    rig.runs(0.6)
    assert kmh(rig) == approx(BRAKED[:-1])
    rig.runs(0.1)
    assert kmh(rig) == approx(BRAKED)
    rig.runs(1.0)
    assert kmh(rig) == approx(BRAKED)


@pytest.mark.parametrize("scale", ["N", "H0"])
def test_the_braking_is_the_same_at_every_scale(scale: str) -> None:
    rig = Rig(far_clear=False)
    rig.bus.publish(SETTINGS_WANTED, {"scale": scale})
    rig.bus.drain()
    rig.crosses("x")
    running(rig)
    reads(rig.bus, ENTRY, "occupied")

    reads(rig.bus, FAR, "occupied")
    rig.runs(1.0)

    assert kmh(rig) == approx(BRAKED)


def test_a_train_at_0_at_the_report_is_written_0_at_once() -> None:
    """Held, its lever at 0, so the move gives it no speed."""
    rig = Rig(MANUAL, far_clear=False)
    takes(rig.bus, rig.train)
    rig.crosses("x")
    reads(rig.bus, ENTRY, "occupied")

    reads(rig.bus, FAR, "occupied")

    assert kmh(rig) == [0.0]
    rig.runs(1.0)
    assert kmh(rig) == [0.0]


# -- the end a train enters by ---------------------------------------------------


def test_a_train_entering_by_a_brakes_from_the_report_of_b() -> None:
    rig = Rig(far_clear=False)
    rig.crosses("x")
    running(rig)
    reads(rig.bus, "x.A", "occupied")
    assert kmh(rig) == []

    reads(rig.bus, "x.B", "occupied")
    rig.runs(1.0)

    assert kmh(rig) == approx(BRAKED)


def test_a_train_entering_by_b_brakes_the_same_from_the_report_of_a() -> None:
    """From `y` back into `x`, in at `x.B`: `x.A` is its far sensor."""
    rig = Rig(far_clear=False)
    stand(rig.bus, rig.train, "y")
    faces(rig.bus, **{rig.train: "y.B-to-A"})
    rig.backs("x")
    running(rig)

    reads(rig.bus, "x.B", "occupied")
    assert kmh(rig) == []
    reads(rig.bus, "x.A", "occupied")
    rig.runs(1.0)

    assert kmh(rig) == approx(BRAKED)


# -- a held train ----------------------------------------------------------------


def test_a_held_train_is_stopped_at_once_and_stands_until_its_throttle_sends_0() -> (
    None
):
    """Its lever asked 30, so the far sensor's report writes `0.0` with no
    braking, and its nonzero frames write `0.0` until it sends `0`
    (#1421)."""
    rig = Rig(MANUAL, far_clear=False)
    rig.crosses("x")
    takes(rig.bus, rig.train)
    turns(rig.bus, rig.train, KMH)
    running(rig)
    reads(rig.bus, ENTRY, "occupied")

    reads(rig.bus, FAR, "occupied")
    assert kmh(rig) == [0.0]
    rig.runs(1.0)
    assert kmh(rig) == [0.0]
    rig.takes_out()

    turns(rig.bus, rig.train, KMH)
    assert kmh(rig) == [0.0]
    turns(rig.bus, rig.train, 10)
    assert kmh(rig) == [0.0, 0.0]
    rig.takes_out()

    turns(rig.bus, rig.train, 0)
    turns(rig.bus, rig.train, 10)
    assert kmh(rig) == [0.5]


# -- a lever's 0 during a braking -------------------------------------------------


def test_a_levers_0_leaves_a_braking_that_falls_faster_than_the_train_as_it_is() -> (
    None
):
    """A throttle takes the train as it brakes. The bench train's
    deceleration is 15 km/h per second, below the final braking rate."""
    rig = braking(taken=True)

    turns(rig.bus, rig.train, 0)

    brakes_on(rig)


def test_a_levers_0_during_a_braking_falls_at_the_trains_deceleration_above_it() -> (
    None
):
    """A throttle takes the train as it brakes, and its locomotive states 60
    down: from the step after the throttle's `0` the speed falls at 60 km/h
    per second, 6 km/h a step."""
    rig = Rig(
        train="rated",
        far_clear=False,
        roster=rated_roster(car("3", up=30, down=60, maximum=80, full_power=25)),
    )
    rig.crosses("x")
    rig.runs(5.0)
    assert kmh(rig)[-1] == KMH
    reads(rig.bus, ENTRY, "occupied")
    reads(rig.bus, FAR, "occupied")
    assert kmh(rig)[-1] == pytest.approx(27.75, abs=ROUNDED)
    rig.takes_out()
    takes(rig.bus, rig.train)

    turns(rig.bus, rig.train, 0)
    rig.runs(1.0)

    assert kmh(rig) == approx([21.75, 15.75, 9.75, 3.75, 0.0])


# -- a loop that comes late -------------------------------------------------------


def lasts(rig: Rig, late: float, stalled: float = 0.0) -> float:
    """How long after now the braking's `0.0` is written, where the loop
    calls `settle()` `late` seconds after each step is due, as a loop that
    waits for `due()` and is then held up does. `stalled` is how late its
    first turn is on top."""
    began = rig.clock.now
    rig.clock.advance(began + stalled)
    while 0.0 not in kmh(rig):
        due = rig.app.due()
        assert due is not None
        settle(rig.bus, rig.app, rig.clock, after=max(due - rig.clock.now, 0.0) + late)
    return rig.clock.now - began


def test_a_loop_late_at_every_step_does_not_lengthen_the_braking() -> None:
    """The braking's last step is due 0.7 s after the far sensor's report. A
    loop 20 ms late at each step writes it 20 ms late, not 7 times that."""
    rig = braking()

    assert lasts(rig, late=0.02) == pytest.approx(0.72, abs=0.001)


def test_a_loop_held_up_catches_the_braking_up() -> None:
    """The steps that came due in 0.3 s are written one a turn, each turn at
    once after the last, and the `0.0` comes when it was due."""
    rig = braking()

    assert lasts(rig, late=0.0, stalled=0.3) == pytest.approx(0.7, abs=0.001)
    assert kmh(rig) == approx(BRAKED[1:])


# -- the curve a braking is read off ----------------------------------------------


def test_a_braking_is_read_off_the_curve_its_train_ran_on() -> None:
    """A row that came while the train ran at its 30 km/h wrote nothing, so
    the train is still on the assumed curve. Its braking falls from there,
    and the row, a line to 100 km/h at full, holds from the next speed
    asked: `x.B` reads `clear` again, so the move into `y` starts the train
    at the 30 km/h of `x`. The row's one point is its first, so the start
    goes to that 30 at once (#1563): 0.3 on the row, where the assumed curve
    gives 0.12."""
    rig = Rig(far_clear=False)
    rig.crosses("x")
    running(rig)
    fitted(rig.bus, "3", line(100))
    assert rig.wrote() == []
    reads(rig.bus, ENTRY, "occupied")

    reads(rig.bus, FAR, "occupied")
    assert kmh(rig) == approx(BRAKED[:1])
    rig.takes_out()
    brakes_on(rig)

    rig.read(FAR, "clear")
    rig.takes_out()
    faces(rig.bus, **{rig.train: "x.A-to-B"})
    rig.crosses("y")
    assert rig.wrote() == [("3", 0.3)]


def test_a_curve_row_that_comes_during_a_braking_moves_no_step_of_it() -> None:
    rig = braking()

    fitted(rig.bus, "3", line(100))

    brakes_on(rig)


# -- what leaves a braking as it is ----------------------------------------------


def test_a_release_in_automatic_writes_nothing_to_a_train_braking() -> None:
    """Taken by a throttle as it brakes, and released."""
    rig = braking(taken=True)

    gives(rig.bus, rig.train)

    brakes_on(rig)


def test_a_switch_to_automatic_writes_nothing_to_a_train_braking() -> None:
    """Granted in `automatic` and finishing its move in `manual`, so the far
    sensor brakes it with no throttle on it."""
    rig = Rig(far_clear=False)
    rig.crosses("x")
    switches(rig.bus, MANUAL)
    running(rig)
    reads(rig.bus, ENTRY, "occupied")
    reads(rig.bus, FAR, "occupied")
    rig.takes_out()

    switches(rig.bus, AUTOMATIC)

    brakes_on(rig)


def test_on_writes_nothing_to_a_train_braking() -> None:
    rig = braking()
    drains(rig.bus)

    powers(rig, "on")

    brakes_on(rig)


# -- what ends a braking at once -------------------------------------------------


def test_a_cut_ends_a_braking_at_once() -> None:
    rig = braking()
    rig.runs(0.3)
    rig.takes_out()

    powers(rig, "off")

    assert kmh(rig) == [0.0]
    rig.runs(1.0)
    assert kmh(rig) == [0.0]


def test_a_removal_ends_a_braking_at_once() -> None:
    rig = braking()
    rig.runs(0.3)
    rig.takes_out()

    removed(rig.bus, rig.train)

    assert kmh(rig) == [0.0]
    rig.runs(1.0)
    assert kmh(rig) == [0.0]


def test_the_overdue_stop_ends_a_braking_at_once() -> None:
    """The far sensor reports 4.8 s into a move allowed 5 s, and reads `clear`
    again before the confirm time, so the move has not ended when the
    allowance runs out 0.2 s into the braking, well before its own `0.0`
    0.7 s in."""
    rig = Rig(far_clear=False)
    rig.bus.publish(SETTINGS_WANTED, {"arrival_allowance": 5})
    rig.bus.drain()
    rig.crosses("x")
    rig.runs(4.8)
    rig.takes_out()
    reads(rig.bus, ENTRY, "occupied")
    reads(rig.bus, FAR, "occupied")
    rig.runs(0.1)
    reads(rig.bus, FAR, "clear")

    rig.runs(0.2)

    written = kmh(rig)
    assert written[:2] == approx(BRAKED[:2])
    assert written[-1] == 0.0
    assert len(written) <= 5
    assert [row["train"] for row in rig.bus.last_values[OVERDUE]["trains"]] == [
        rig.train
    ]
    rig.takes_out()
    rig.runs(1.0)
    assert kmh(rig) == []


# -- a move acted on during a braking ---------------------------------------------


def test_a_move_onward_ends_the_braking_and_the_train_goes_on_from_its_speed() -> None:
    """Two steps into the braking, at 18.75 km/h, the move into `y` takes the
    train on, its front past `x.B`: from the next step, due as the braking's
    was, the speed rises from there at the bench's 10 km/h per second, 1 km/h
    a step."""
    rig = braking()
    rig.runs(0.2)
    assert kmh(rig) == approx(BRAKED[1:3])
    rig.takes_out()

    faces(rig.bus, **{rig.train: "x.A-to-B"})
    rig.crosses("y")

    assert kmh(rig) == []
    rig.runs(1.0)
    assert kmh(rig) == approx([18.75 + step for step in range(1, 11)])


def test_a_move_back_out_is_acted_on_only_after_the_brakings_0() -> None:
    rig = braking()
    faces(rig.bus, **{rig.train: "x.B-to-A"})
    rig.backs("w")
    assert rig.app.position[rig.train] == "x"

    rig.runs(0.6)
    assert rig.app.position[rig.train] == "x"
    assert kmh(rig) == approx(BRAKED[1:-1])

    rig.runs(0.1)
    assert kmh(rig)[:STEPS] == approx(BRAKED[1:])
    assert rig.app.position[rig.train] == "w"


def test_a_running_train_sent_on_towards_a_far_sensor_already_reporting_brakes() -> (
    None
):
    """The move into `y` is acted on while `y.B`, its far sensor, has an
    `occupied` count running: the train brakes from the speed it runs through
    `x` at."""
    rig = Rig(far_clear=False)
    rig.crosses("x")
    running(rig)
    reads(rig.bus, "y.B", "occupied")

    faces(rig.bus, **{rig.train: "x.A-to-B"})
    rig.crosses("y")

    assert kmh(rig) == approx(BRAKED[:1])
    rig.takes_out()
    brakes_on(rig)


# -- a move held for a braking that a stop at once ends ---------------------------


def held_back(driving: str = AUTOMATIC) -> Rig:
    """A train braking in `x` after its arrival there, and a move back into
    `w` held for the `0.0` its braking ends with. In `manual` a throttle
    holds it, taken as it brakes."""
    rig = braking(taken=driving == MANUAL)
    switches(rig.bus, driving)
    settle(rig.bus, rig.app, rig.clock, after=0.3)
    faces(rig.bus, **{rig.train: "x.B-to-A"})
    rig.backs("w")
    assert rig.app.position[rig.train] == "x"
    rig.takes_out()
    return rig


def test_a_move_held_for_a_braking_that_a_cut_ends_is_acted_on_at_on() -> None:
    rig = held_back()

    powers(rig, "off")
    rig.settle()
    assert kmh(rig) == [0.0]
    assert rig.app.position[rig.train] == "x"

    powers(rig, "on")
    assert rig.app.position[rig.train] == "w"
    assert kmh(rig) == [0.0, 0.5]


def test_a_move_held_for_a_braking_that_a_release_ends_is_acted_on() -> None:
    """In `manual` a release stops the train at once, and the move it was
    held for is acted on with nothing written, as any move in `manual` is."""
    rig = held_back(MANUAL)

    gives(rig.bus, rig.train)
    assert kmh(rig) == [0.0]

    rig.settle()
    assert rig.app.position[rig.train] == "w"
    assert kmh(rig) == [0.0]


def test_a_withdrawal_asked_as_a_train_brakes_is_answered_at_the_brakings_0() -> None:
    """The move back out is held for the `0.0`, and so is the ask for it: the
    arrival, 0.3 s into the braking, answers nothing and stops nothing."""
    rig = braking()
    faces(rig.bus, **{rig.train: "x.B-to-A"})
    rig.backs("w")
    answered = heard(rig.bus, MOVE_WITHDRAWN)
    rig.bus.publish(WITHDRAW_WANTED, THE_MOVE_BACK)
    rig.bus.drain()

    rig.runs(0.6)
    assert answered == []
    assert kmh(rig) == approx(BRAKED[1:-1])

    rig.runs(0.1)
    assert kmh(rig)[STEPS - 1] == 0.0
    assert [payload for _topic, payload in answered] == [THE_MOVE_BACK]
    assert rig.app.position[rig.train] == "x"
    assert set(kmh(rig)[STEPS:]) <= {0.0}
