"""A train brakes to rest over the stopping distance of the end it leaves its
block by: the cases the system tests are too coarse for
(`tests/system/test_far_sensor_stop.py`, rails49/.github#90).

Run on the line of `test_arrival.py`, a train standing in `w` with its nose to
`w.B`, moved at 30 km/h. No curve row is published, so each row is the km/h
over the 250 km/h assumed at full. At 30 km/h in N a train runs at 52.08 mm/s,
so over 100 mm its braking lasts 3.84 s, at 7.81 km/h per second: a first
step in the turn of the far sensor's report, and 38 more a tenth of a second
apart, the last writing `0.0`.
"""

from itertools import pairwise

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
    tunes,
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
X_100 = {"x": {"B": 100}}
"""`x.B`, the end a train entering `x` from `w` leaves by, gives 100 mm."""
STEPS = 38
"""The steps of that braking after its first."""
ROUNDED = 0.001
"""What two rows, each a fraction rounded to six places, may put a difference
in km/h out by."""


def falls(written: list[float]) -> list[float]:
    """What each speed written took off the one before, in km/h."""
    return [before - after for before, after in pairwise(written)]


def running(rig: Rig) -> Rig:
    """The train run up to the 30 km/h it was asked, the steps taken out."""
    rig.runs(3.0)
    assert kmh(rig)[-1] == KMH
    rig.takes_out()
    return rig


def braking(driving: str = AUTOMATIC) -> Rig:
    """A train into `x` at 30 km/h whose far sensor has just reported, with
    100 mm to stop in: the first step of its braking written and taken out.
    In `manual` a throttle holds it, the lever at 30."""
    rig = Rig(driving, stopping=X_100)
    rig.crosses("x", KMH)
    if driving == MANUAL:
        takes(rig.bus, rig.train)
        turns(rig.bus, rig.train, KMH)
    running(rig)
    reads(rig.bus, ENTRY, "occupied")
    reads(rig.bus, FAR, "occupied")
    assert kmh(rig) == [pytest.approx(29.609, abs=ROUNDED)]
    rig.takes_out()
    return rig


def brakes_on(rig: Rig, steps: int = STEPS) -> None:
    """Nothing written in this turn, and the braking under way going on to
    its `0.0`: `steps` more steps, each taking off the same."""
    assert kmh(rig) == []
    rig.runs(steps / 10 + 1.0)
    written = kmh(rig)
    assert len(written) == steps
    assert written[-1] == 0.0
    assert falls(written)[:-1] == [pytest.approx(0.781, abs=ROUNDED)] * (steps - 2)


def powers(rig: Rig, word: str) -> None:
    rig.bus.publish(POWER_WANTED, {"power": word})
    rig.bus.drain()


# -- how long a braking lasts ---------------------------------------------------


@pytest.mark.parametrize(
    ("scale", "lasts", "steps"), [("N", 3.84, 38), ("H0", 2.09, 21)]
)
def test_the_brakings_length_follows_the_scale(
    scale: str, lasts: float, steps: int
) -> None:
    """Over 100 mm from 30 km/h, which is 52.08 mm/s in N and 95.79 mm/s in
    H0: 2 × 100 ÷ that."""
    rig = Rig(stopping=X_100)
    rig.bus.publish(SETTINGS_WANTED, {"scale": scale})
    rig.bus.drain()
    rig.crosses("x", KMH)
    running(rig)
    reads(rig.bus, ENTRY, "occupied")

    reads(rig.bus, FAR, "occupied")
    rig.runs(5.0)

    written = kmh(rig)
    assert len(written) == 1 + steps
    assert written.count(0.0) == 1
    assert written[-1] == 0.0
    a_step = written[1] - written[2]
    assert KMH / (a_step / 0.1) == pytest.approx(lasts, abs=0.01)
    assert KMH - written[0] == pytest.approx(a_step / 2, abs=ROUNDED)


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
    """The braking's last step is due 3.8 s after the far sensor's report. A
    loop 20 ms late at each step writes it 20 ms late, not 38 times that."""
    rig = braking()

    assert lasts(rig, late=0.02) == pytest.approx(3.82, abs=0.001)


def test_a_loop_held_up_for_a_second_catches_the_braking_up() -> None:
    """The steps that came due in that second are written one a turn, each
    turn at once after the last, and the `0.0` comes when it was due."""
    rig = braking()

    assert lasts(rig, late=0.0, stalled=1.0) == pytest.approx(3.8, abs=0.001)
    assert len(kmh(rig)) == STEPS


# -- the curve a braking is read off ----------------------------------------------


def test_a_braking_is_read_off_the_curve_its_train_ran_on() -> None:
    """A row that came while the train ran at its 30 km/h wrote nothing, so
    the train is still on the assumed curve. Its braking falls from there,
    and the row, a line to 100 km/h at full, holds from the next speed
    asked. The row's one point is its first, so the start goes to the 30
    asked at once (#1563): 0.3 on the row, where the assumed curve gives
    0.12."""
    rig = Rig(stopping=X_100)
    rig.crosses("x", KMH)
    running(rig)
    fitted(rig.bus, "3", line(100))
    assert rig.wrote() == []
    reads(rig.bus, ENTRY, "occupied")

    reads(rig.bus, FAR, "occupied")
    assert kmh(rig) == [pytest.approx(29.609, abs=ROUNDED)]
    rig.takes_out()
    brakes_on(rig)

    rig.takes_out()
    faces(rig.bus, **{rig.train: "x.A-to-B"})
    rig.crosses("y", KMH)
    assert rig.wrote() == [("3", 0.3)]


def test_a_curve_row_that_comes_during_a_braking_moves_no_step_of_it() -> None:
    rig = braking()

    fitted(rig.bus, "3", line(100))

    brakes_on(rig)


# -- the end a train leaves by ---------------------------------------------------

BOTH = {"x": {"A": 50, "B": 100}}
"""The two ends of `x` give different distances."""


def test_a_train_entering_by_a_brakes_over_the_stopping_distance_of_b() -> None:
    rig = Rig(stopping=BOTH)
    rig.crosses("x", KMH)
    running(rig)
    reads(rig.bus, "x.A", "occupied")

    reads(rig.bus, "x.B", "occupied")
    rig.runs(5.0)

    written = kmh(rig)
    assert len(written) == 1 + 38
    assert KMH / ((written[1] - written[2]) / 0.1) == pytest.approx(3.84, abs=0.01)


def test_a_train_entering_by_b_brakes_over_the_stopping_distance_of_a() -> None:
    """From `y` back into `x`, in at `x.B`: `x.A` is its far sensor, and its
    50 mm are what the train stops in, for 2 × 50 ÷ 52.08 = 1.92 s."""
    rig = Rig(stopping=BOTH)
    stand(rig.bus, rig.train, "y")
    faces(rig.bus, **{rig.train: "y.B-to-A"})
    rig.backs("x", KMH)
    running(rig)

    reads(rig.bus, "x.B", "occupied")
    assert kmh(rig) == []
    reads(rig.bus, "x.A", "occupied")
    rig.runs(5.0)

    written = kmh(rig)
    assert len(written) == 1 + 19
    assert written[-1] == 0.0
    assert KMH / ((written[1] - written[2]) / 0.1) == pytest.approx(1.92, abs=0.01)


# -- a lever's 0 during a braking -------------------------------------------------


def test_a_levers_0_during_a_braking_slows_the_train_at_its_deceleration() -> None:
    """The braking over 100 mm falls at 7.81 km/h per second and would last
    3.84 s. A second into it the train is at 21.8 km/h and its throttle sends
    `0`: from the next step the speed falls at the train's 15 km/h per
    second, 1.5 km/h a step, and the `0.0` is written 1.5 s after the
    frame."""
    rig = braking(MANUAL)
    rig.runs(1.0)
    assert kmh(rig)[-1] == pytest.approx(21.797, abs=ROUNDED)
    rig.takes_out()

    turns(rig.bus, rig.train, 0)
    assert kmh(rig) == []
    rig.runs(1.4)
    written = kmh(rig)
    assert len(written) == 14
    assert falls([21.797, *written]) == [pytest.approx(1.5, abs=ROUNDED)] * 14
    rig.runs(0.1)
    assert kmh(rig)[-1] == 0.0

    # The train waits for no further `0`, and nothing follows the `0.0`.
    rig.takes_out()
    rig.runs(1.0)
    assert kmh(rig) == []
    turns(rig.bus, rig.train, 10)
    assert kmh(rig) == [0.5]


def test_a_levers_0_leaves_a_braking_that_falls_faster_as_it_is() -> None:
    """From 60 km/h over 100 mm the braking lasts 1.92 s, at 31.25 km/h per
    second: a first step and 19 more, the last writing `0.0`."""
    rig = Rig(MANUAL, stopping=X_100)
    rig.crosses("x", 60)
    takes(rig.bus, rig.train)
    turns(rig.bus, rig.train, 60)
    rig.runs(6.0)
    assert kmh(rig)[-1] == 60
    reads(rig.bus, ENTRY, "occupied")
    reads(rig.bus, FAR, "occupied")
    rig.takes_out()

    turns(rig.bus, rig.train, 0)
    rig.runs(3.0)

    written = kmh(rig)
    assert len(written) == 19
    assert written[-1] == 0.0
    assert falls(written)[:-1] == [pytest.approx(3.125, abs=ROUNDED)] * 17


def test_a_levers_0_during_a_braking_falls_at_the_trains_deceleration_above_it() -> (
    None
):
    """The same braking from 60 km/h at 31.25 km/h per second, of a train
    whose locomotive states 40 down: from the next step the speed falls at
    its 40 km/h per second, 4 km/h a step. Its full-power speed, 25 % of 80,
    20 km/h, is below the speed, and changes neither."""
    rig = Rig(
        MANUAL,
        train="rated",
        stopping=X_100,
        roster=rated_roster(car("3", up=30, down=40, maximum=80, full_power=25)),
    )
    rig.crosses("x", 60)
    takes(rig.bus, rig.train)
    turns(rig.bus, rig.train, 60)
    rig.runs(5.0)
    assert kmh(rig)[-1] == 60
    reads(rig.bus, ENTRY, "occupied")
    reads(rig.bus, FAR, "occupied")
    assert kmh(rig)[-1] == pytest.approx(58.438, abs=ROUNDED)
    rig.takes_out()

    turns(rig.bus, rig.train, 0)
    rig.runs(2.0)

    written = kmh(rig)
    assert written[-1] == 0.0
    assert falls([58.4375, *written])[:-1] == [pytest.approx(4.0, abs=ROUNDED)] * 14


def test_a_deceleration_tuned_after_a_levers_0_during_a_braking_applies_next() -> None:
    """The braking over 100 mm, its throttle's `0` a second in: the speed
    falls at the train's 15 km/h per second, 1.5 km/h a step, and from the
    step after its throttle tunes it to 30 down, 3 km/h a step."""
    rig = braking(MANUAL)
    rig.runs(1.0)
    rig.takes_out()
    turns(rig.bus, rig.train, 0)
    rig.runs(0.2)
    before = kmh(rig)
    rig.takes_out()

    tunes(rig.bus, rig.train, 10, 30, 20)
    rig.runs(0.2)

    assert falls([21.797, *before, *kmh(rig)]) == [
        pytest.approx(fall, abs=ROUNDED) for fall in (1.5, 1.5, 3.0, 3.0)
    ]


# -- what leaves a braking as it is ----------------------------------------------


def test_a_release_in_automatic_writes_nothing_to_a_train_braking() -> None:
    rig = Rig(stopping=X_100)
    takes(rig.bus, rig.train)
    rig.crosses("x", KMH)
    turns(rig.bus, rig.train, KMH)
    running(rig)
    reads(rig.bus, ENTRY, "occupied")
    reads(rig.bus, FAR, "occupied")
    rig.takes_out()

    gives(rig.bus, rig.train)

    brakes_on(rig)


def test_a_switch_to_automatic_writes_nothing_to_a_train_braking() -> None:
    """Granted in `automatic` and finishing its move in `manual`, so the far
    sensor brakes it with no throttle on it."""
    rig = Rig(stopping=X_100)
    rig.crosses("x", KMH)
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
    rig.runs(1.0)
    rig.takes_out()

    powers(rig, "off")

    assert kmh(rig) == [0.0]
    rig.runs(4.0)
    assert kmh(rig) == [0.0]


def test_a_removal_ends_a_braking_at_once() -> None:
    rig = braking()
    rig.runs(1.0)
    rig.takes_out()

    removed(rig.bus, rig.train)

    assert kmh(rig) == [0.0]
    rig.runs(4.0)
    assert kmh(rig) == [0.0]


def test_the_overdue_stop_ends_a_braking_at_once() -> None:
    """The far sensor reports 4.5 s into a move allowed 5 s, and reads `clear`
    again before the confirm time, so the move has not ended when the
    allowance runs out half a second into the braking."""
    rig = Rig(stopping=X_100)
    rig.bus.publish(SETTINGS_WANTED, {"arrival_allowance": 5})
    rig.bus.drain()
    rig.crosses("x", KMH)
    rig.runs(4.5)
    rig.takes_out()
    reads(rig.bus, ENTRY, "occupied")
    reads(rig.bus, FAR, "occupied")
    rig.runs(0.2)
    reads(rig.bus, FAR, "clear")

    rig.runs(0.5)

    written = kmh(rig)
    assert written[-1] == 0.0
    assert 6 <= len(written) <= 8
    assert [row["train"] for row in rig.bus.last_values[OVERDUE]["trains"]] == [
        rig.train
    ]
    rig.takes_out()
    rig.runs(4.0)
    assert kmh(rig) == []


# -- a move acted on towards a far sensor already reporting ----------------------


def test_a_running_train_sent_on_towards_a_far_sensor_already_reporting_brakes() -> (
    None
):
    """The move into `y` is acted on while `y.B`, its far sensor, has an
    `occupied` count running: the train brakes over that end's 100 mm from
    the speed it runs through `x` at."""
    rig = Rig(stopping={"y": {"B": 100}})
    rig.crosses("x", KMH)
    running(rig)
    reads(rig.bus, "y.B", "occupied")

    faces(rig.bus, **{rig.train: "x.A-to-B"})
    rig.crosses("y", KMH)

    assert kmh(rig) == [pytest.approx(29.609, abs=ROUNDED)]
    rig.takes_out()
    brakes_on(rig)


# -- a move held for a braking that a stop at once ends ---------------------------


def held_back(driving: str = AUTOMATIC) -> Rig:
    """A train braking in `x` after its arrival there, and a move back into
    `w` held for the `0.0` its braking ends with."""
    rig = braking(driving)
    settle(rig.bus, rig.app, rig.clock, after=0.3)
    faces(rig.bus, **{rig.train: "x.B-to-A"})
    rig.backs("w", KMH)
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
    rig.backs("w", KMH)
    answered = heard(rig.bus, MOVE_WITHDRAWN)
    rig.bus.publish(WITHDRAW_WANTED, THE_MOVE_BACK)
    rig.bus.drain()

    rig.runs(3.7)
    assert answered == []
    assert len(kmh(rig)) == STEPS - 1
    assert 0.0 not in kmh(rig)

    rig.runs(0.1)
    assert kmh(rig)[STEPS - 1] == 0.0
    assert [payload for _topic, payload in answered] == [THE_MOVE_BACK]
    assert rig.app.position[rig.train] == "x"
    assert set(kmh(rig)[STEPS:]) <= {0.0}
