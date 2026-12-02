"""The sign of a speed reads the train's leading end (#1513, spec #1509).

`tc49/schedule/state/facing` states beside each train's facing its leading
end: which end of the train, in its roster entry's car order, goes first when
it runs the way it faces. A positive speed moves a train head first. A car
runs its own forward where the movement is head first and the car is coupled
`forward`, or rear first and coupled `reverse`. The movement is head first
where it is nose-first and the leading end is `head`, or propelled and `rear`.

On the bench railroad a train in `up_w` departs through `up_w.B`: facing
`up_w.A-to-B` is nose-first over `to_dn` and `up_w.B-to-A` propelled.

A move is signed once, when it is acted on: a facing row arriving later
changes no step of it. A lever is signed at each frame.
"""

import pytest

from tc49.layout import LayoutInterface
from tc49.lib.bus import InProcessBus, Payload
from tc49.lib.clock import Clock
from tests.layout.railroad import (
    align,
    commanded,
    energised,
    fitted,
    leads,
    line,
    move,
    reads,
    runs,
    speeds,
    stand,
    takes,
    turns,
)
from tests.layout.test_arrival import ENTRY, FAR, Rig, cautioned
from tests.layout.test_braking import X_100, running
from tests.layout.test_momentum import kmh
from tests.layout.test_throttle import granted, live

NOSE_FIRST = "up_w.A-to-B"
PROPELLED = "up_w.B-to-A"

COMBINATIONS = [
    (NOSE_FIRST, "head", 1.0),
    (NOSE_FIRST, "rear", -1.0),
    (PROPELLED, "head", -1.0),
    (PROPELLED, "rear", 1.0),
]
"""Each facing and leading end, with the sign a `forward` car is written."""

Rigged = tuple[InProcessBus, LayoutInterface, Clock, list[tuple[str, Payload]]]


def placed(train: str, facing: str, leading: str) -> Rigged:
    """A live railroad with `train` standing in `up_w`, its facing and leading
    end as stated, the way over the crossover set, and every traction write
    from there on."""
    bus, app, clock = live()
    energised(bus)
    stand(bus, train, "up_w")
    leads(bus, {train: facing}, {train: leading})
    align(bus, "crossover", "to_dn")
    return bus, app, clock, commanded(bus)


# -- a move ---------------------------------------------------------------------


@pytest.mark.parametrize(("facing", "leading", "sign"), COMBINATIONS)
def test_a_move_signs_a_forward_car_by_its_facing_and_leading_end(
    facing: str, leading: str, sign: float
) -> None:
    """150 km/h of the 250 assumed at full."""
    bus, app, clock, written = placed("single", facing, leading)
    move(bus, "single", "crossover", "to_dn", "dn_e", 150)
    runs(bus, app, clock, 15.0)

    assert speeds(written)[-1:] == [("3", sign * 0.6)]


@pytest.mark.parametrize(("facing", "leading", "sign"), COMBINATIONS)
def test_a_move_signs_a_top_and_tail_set_opposite(
    facing: str, leading: str, sign: float
) -> None:
    """Car 8 is coupled `forward` and car 4 `reverse`: car 4 gets the other
    sign in each combination."""
    bus, app, clock, written = placed("topped", facing, leading)
    move(bus, "topped", "crossover", "to_dn", "dn_e", 125)
    runs(bus, app, clock, 12.5)

    assert speeds(written)[-2:] == [("8", sign * 0.5), ("4", -sign * 0.5)]


@pytest.mark.parametrize(("facing", "leading", "sign"), COMBINATIONS)
def test_each_car_reads_the_points_of_the_way_it_runs(
    facing: str, leading: str, sign: float
) -> None:
    """At 60 km/h car 8 runs 0.5 on its `forward` points and 0.3 on its
    `reverse` ones, and car 4 runs 0.4 and 0.3."""
    bus, app, clock, written = placed("topped", facing, leading)
    fitted(bus, "8", line(120), line(200))
    fitted(bus, "4", line(150), line(200))
    move(bus, "topped", "crossover", "to_dn", "dn_e", 60)
    runs(bus, app, clock, 6.0)

    head_first = [("8", 0.5), ("4", -0.3)]
    rear_first = [("8", -0.3), ("4", 0.4)]
    assert speeds(written)[-2:] == (head_first if sign > 0 else rear_first)


def test_a_train_with_a_facing_and_no_leading_end_has_its_move_held() -> None:
    """The reader of the row leaves such a train out, so it has no facing
    here: its move waits for a row that states both."""
    bus, app, clock, written = placed("single", NOSE_FIRST, "head")
    leads(bus, {"single": NOSE_FIRST}, {})
    move(bus, "single", "crossover", "to_dn", "dn_e", 150)
    runs(bus, app, clock, 1.0)

    assert speeds(written) == []
    assert app.position == {"single": "up_w"}


# -- a move is signed once -------------------------------------------------------

TURNED = [
    pytest.param({"single": "w.B-to-A"}, id="turn-around"),
    pytest.param({"single": "w.A-to-B"}, id="front-at-other-end"),
]
"""Rows that change the leading end of the line's train to `rear`: one that
turns its facing with it, and one that leaves its facing."""


@pytest.mark.parametrize("facing", TURNED)
def test_every_later_step_keeps_the_sign_of_the_first(
    facing: dict[str, str],
) -> None:
    rig = Rig()
    rig.crosses()
    rig.runs(1.0)
    rig.takes_out()

    leads(rig.bus, facing, {"single": "rear"})
    rig.runs(5.0)

    written = kmh(rig)
    assert written[-1] == 60.0
    assert all(speed > 0.0 for speed in written)


@pytest.mark.parametrize("facing", TURNED)
def test_a_caution_drop_after_a_new_row_keeps_the_sign(
    facing: dict[str, str],
) -> None:
    rig = cautioned()
    leads(rig.bus, facing, {"single": "rear"})
    reads(rig.bus, ENTRY, "occupied")
    rig.runs(5.0)

    written = kmh(rig)
    assert written[-1] == 30.0
    assert all(speed > 0.0 for speed in written)


@pytest.mark.parametrize("facing", TURNED)
def test_a_braking_after_a_new_row_keeps_the_sign(facing: dict[str, str]) -> None:
    rig = Rig(stopping=X_100)
    rig.crosses("x", 30)
    running(rig)
    leads(rig.bus, facing, {"single": "rear"})
    reads(rig.bus, FAR, "occupied")
    rig.runs(5.0)

    written = kmh(rig)
    assert written[-1] == 0.0
    assert all(speed > 0.0 for speed in written[:-1])


# -- a lever -------------------------------------------------------------------


def held(leading: str) -> Rigged:
    """A live railroad with `single` standing in `up_w` facing nose-first
    over `to_dn` with the leading end stated, a throttle holding it and a move
    granted, and every traction write from there on."""
    bus, app, clock = live()
    energised(bus)
    stand(bus, "single", "up_w")
    leads(bus, {"single": NOSE_FIRST}, {"single": leading})
    takes(bus, "single")
    granted(bus, "single")
    return bus, app, clock, commanded(bus)


@pytest.mark.parametrize(
    ("leading", "lever", "written"),
    [
        ("head", 150, 0.6),
        ("rear", 150, -0.6),
        ("head", -150, -0.6),
        ("rear", -150, 0.6),
    ],
)
def test_a_lever_signs_a_forward_car_by_the_leading_end(
    leading: str, lever: float, written: float
) -> None:
    """A positive lever drives the train the way it faces."""
    bus, app, clock, every = held(leading)
    turns(bus, "single", lever)
    runs(bus, app, clock, 15.0)

    assert speeds(every)[-1:] == [("3", written)]


def test_a_lever_for_a_train_with_no_leading_end_writes_nothing() -> None:
    bus, app, clock, every = held("head")
    leads(bus, {"single": NOSE_FIRST}, {})
    turns(bus, "single", 150)
    runs(bus, app, clock, 1.0)

    assert speeds(every) == []


def test_a_lever_after_the_leading_end_changes_under_it_is_a_reversal() -> None:
    """A frame is signed with the leading end held when it arrives, so the
    same positive lever after the change reverses the running train: it
    writes `0.0` until the throttle sends `0` (ADR-0084). After the `0` it
    drives the train rear first."""
    bus, app, clock, every = held("head")
    turns(bus, "single", 150)
    runs(bus, app, clock, 15.0)
    assert speeds(every)[-1:] == [("3", 0.6)]

    leads(bus, {"single": NOSE_FIRST}, {"single": "rear"})
    every.clear()
    turns(bus, "single", 150)
    assert speeds(every) == [("3", 0.0)]

    turns(bus, "single", 0)
    turns(bus, "single", 150)
    runs(bus, app, clock, 15.0)
    assert speeds(every)[-1:] == [("3", -0.6)]
